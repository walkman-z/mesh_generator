"""边界褶边生成器：编辑模式下选中边界边，从它生成焊进原网格的褶边。

- 算子 meshgen.add_frill：读选中的边界边（闭合的一圈，或一段连续的开链），
  生成褶边面并焊在边界顶点上；
- 参数组 FrillSettings：存在物体上，N 面板实时调整；改动时按记录的边界重挂
  （bmesh 增量：删旧褶边面/顶点、再挂新面，原网格一字不动）；
- 失效契约：边界顶点位置和生成时的顶点数被记录，重挂前校验——用户在此期间
  编辑了原网格（顶点数变了、边界顶点位置变了）就拒绝并提示解除后重新生成。
"""

import random
import time

import bmesh
import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                        PointerProperty)
from bpy.types import Operator, PropertyGroup

from . import frill_math, live
from .frill_math import BoundaryLoop, FrillParams, loop_frames
from .ruffle_math import TRANSITION_QUAD, TRANSITION_TRI

SETTINGS = "meshgen_frill"    # 参数组在物体上的属性名
KIND = 'FRILL'

VERTEX_LIMIT = 200_000       # 单条褶边新增顶点上限（比整裙宽松，重挂是增量的）

_D = FrillParams()

MIN_LOOP = 8                 # 环的最少点数（太少的环挂不出有意义的波浪）


def frill_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        'ruffle_width': FloatProperty(
            name="褶边宽度", default=_D.ruffle_width, min=0.001, soft_max=5.0, **options),
        'flare_edge': FloatProperty(
            name="自由边外张角 (°)", default=_D.flare_edge, min=0.0, max=180.0,
            description="褶边在自由边处与缝线处方向的夹角，90 为水平向外；"
                        "缝线处固定沿原网格的面延伸方向", **options),
        'levels': IntProperty(
            name="细分级数", default=_D.levels, min=1, max=5,
            description="逐级加密的次数；每级把点数乘以下面的细分倍数", **options),
        'rows_per_level': IntProperty(
            name="每级行数", default=_D.rows_per_level, min=1, soft_max=16, **options),
        'row_bias': FloatProperty(
            name="行距偏向缝线", default=_D.row_bias, min=0.2, soft_max=4.0,
            description="大于 1 时缝线一侧的行更密", **options),
        'transition': EnumProperty(
            name="过渡带",
            items=[
                (TRANSITION_QUAD, "全四边", "全部为四边形；要求倍数为 2、环点数为偶数"),
                (TRANSITION_TRI, "三角 + 四边", "每个粗环顶点下方一个三角和一个四边；"
                                                 "支持 2~6 倍细分"),
            ],
            default=_D.transition, **options),
        'subdiv': IntProperty(
            name="细分倍数", default=_D.subdiv, min=2, max=6,
            description="每级把点数乘几倍。全四边只能用 2 倍；三角 + 四边可到 6 倍", **options),
        'waves_big': IntProperty(
            name="大周期数", default=_D.waves_big, min=1,
            description="大波一圈的数量，任何整数都有效，最多到环点数", **options),
        'amp_big': FloatProperty(
            name="褶深", default=_D.amp_big, min=0.0, max=1.0,
            description="波峰到波谷的里外摆幅，按褶边宽度的比例；"
                        "褶只在缝线平面内一进一出，高度不变", **options),
        'phase_big': FloatProperty(
            name="大波相位 (°)", default=_D.phase_big, min=-360.0, max=360.0, **options),
        'big_power': FloatProperty(
            name="褶深增长指数", default=_D.big_power, min=0.1, soft_max=4.0,
            description="褶深从缝线到自由边的增长曲线；1 为均匀加深，越大缝线附近越平", **options),
        'crease_smooth': FloatProperty(
            name="褶片饱满度", default=_D.crease_smooth, min=0.0, max=1.0,
            description="越大褶片越宽越饱满、片间折痕越清楚；越小越接近柔和正弦，褶片连绵圆滑",
            **options),
        'peak_width': FloatProperty(
            name="褶顶占宽", default=_D.peak_width, min=0.15, max=0.85,
            description="褶顶在环向上占的比例（占空比）：0.5 时褶顶与褶谷等宽、形状相同；"
                        "越大褶顶越宽、褶谷越窄", **options),
        'waves_small': IntProperty(
            name="小周期数", default=_D.waves_small, min=0,
            description="细褶一圈的数量，0 不加；最多到环点数的 2 倍；只出现在第二次细分之后",
            **options),
        'amp_small': FloatProperty(
            name="小波幅度", default=_D.amp_small, min=0.0, max=1.0,
            description="叠在大褶上的细褶摆幅，按褶边宽度的比例，"
                        "同样只在缝线平面内起伏，只出现在第二次细分之后", **options),
        'phase_small': FloatProperty(
            name="小波相位 (°)", default=_D.phase_small, min=-360.0, max=360.0, **options),
        'jitter': FloatProperty(
            name="随机起伏", default=_D.jitter, min=0.0, max=1.0,
            description="每个波的幅度随机加减的比例，0 为严格周期", **options),
        'seed': IntProperty(
            name="随机种子", default=_D.seed, **options),
        'smooth_shade': BoolProperty(
            name="平滑着色", default=_D.smooth_shade,
            description="褶边面按面启用平滑着色", **options),
    }


def _internal_props():
    """参数组里的内部属性：关联标记、失效提示、环记录。"""
    from bpy.props import BoolProperty, IntProperty, StringProperty
    return {
        'is_generated': BoolProperty(default=False, options={'HIDDEN'}),
        'rebuild_error': StringProperty(default="", options={'HIDDEN'}),
        'vertex_base': IntProperty(default=0, options={'HIDDEN'}),
        'expected_count': IntProperty(
            default=0, options={'HIDDEN'},
            description="上次重建后的总顶点数；两次重挂之间它变了说明用户动过网格"),
        'loop_data': StringProperty(default="", options={'HIDDEN'}),
    }


def read_boundary_loop(context):
    """读编辑模式下选中的边，走成一条链（闭合的一圈，或一段开链）。

    不要求选中的边是边界边：内部边上也能长褶边。

    两种情形的区别：
    - 边界边只有一侧有面。褶边焊上去后那条边被 2 个面共用，仍是流形，
      褶边沿原面的延续方向长出去（像荷叶边）。
    - 内部边两侧都有面。褶边焊上去后那条边会被 3 个面共用——这在 Blender 里
      合法（能显示、能渲染），但拓扑上不是流形。褶边会从布面立起来
      （沿 flar_edge 从面内转向面外），不会穿模。

    返回 (ok, 顶点索引列表, 坐标列表, 每点相邻面法向列表, closed, 提示文字)。
    校验：选中的边必须连成一条链（不分支、不多段）；点数 >= MIN_LOOP。
    """
    obj = context.edit_object
    if obj is None or obj.type != 'MESH':
        return False, None, None, None, None, False, "请在网格物体的编辑模式下选中一段边"
    me = obj.data
    bm = bmesh.from_edit_mesh(me)
    bm.edges.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    sel_edges = [e for e in bm.edges if e.select]
    if not sel_edges:
        return False, None, None, None, None, False, \
            "没有选中任何边：请选中一段连续的边（或 Alt+点击选中一整圈循环边）"

    # 选中的边必须连成一条链：每个顶点最多连 2 条选中边，且全连通
    deg = {}
    for e in sel_edges:
        for v in e.verts:
            deg[v] = deg.get(v, 0) + 1
    if any(d > 2 for d in deg.values()):
        return False, None, None, None, None, False, \
            "选中的边在某个顶点处分叉了，请只选一条连续的线"
    ends = [v for v, d in deg.items() if d == 1]
    if len(ends) == 0:
        closed = True
        start = sel_edges[0].verts[0]
    elif len(ends) == 2:
        closed = False
        start = ends[0]
    else:
        return False, None, None, None, None, False, \
            "选中的边没有连成一条线（可能是几段分开的边），请选连续的一条"

    # 从一端（或闭合时任一点）沿选中边走出顶点顺序
    chain_verts = [start]
    cur_v = start
    used = set()
    while True:
        nxt = None
        for e in cur_v.link_edges:
            if e.select and e not in used:
                nxt = e
                break
        if nxt is None:
            break
        used.add(nxt)
        cur_v = nxt.verts[0] if nxt.verts[1] is cur_v else nxt.verts[1]
        if cur_v is start:
            break                      # 闭合，回到起点
        chain_verts.append(cur_v)
    if len(used) != len(sel_edges):
        return False, None, None, None, None, False, \
            "选中的边有断开的部分，请选连续的一条线"

    n = len(chain_verts)
    if n < MIN_LOOP:
        return False, None, None, None, None, False, f"这条线只有 {n} 个顶点，至少需要 {MIN_LOOP}"

    # 校正遍历方向：从任意一端出发，顺/逆取决于 Blender 内部的边顺序。
    # 方向错了，整片褶边会朝另一侧长（法线也跟着翻）。
    # 判据只在**全边界**链上成立：边界边只有一个相邻面，可以判定原网格面沿
    # 哪边走。内部边两侧各有一个面、方向相反，无论怎么走都"有一个同向"，
    # 判不出唯一答案——这种情况交给 loop_frames 的质心判据决定朝哪一侧。
    if all(e.is_boundary for e in sel_edges):
        v0, v1 = chain_verts[0], chain_verts[1]
        face = next((f for f in v0.link_faces if v1 in f.verts), None)
        if face is not None:
            order = list(face.verts)
            forward = any(order[i] is v0 and order[(i + 1) % len(order)] is v1
                          for i in range(len(order)))
            if not forward:
                chain_verts.reverse()      # 反向后每条边界边都与原网格面反向

    points = [tuple(v.co) for v in chain_verts]
    normals, face_centers = [], []
    for v in chain_verts:
        fs = v.link_faces
        normals.append([tuple(f.normal) for f in fs] or [(0.0, 0.0, 1.0)])
        face_centers.append([tuple(f.calc_center_median()) for f in fs])
    bm.verts.ensure_lookup_table()
    indices = [v.index for v in chain_verts]
    return True, indices, points, normals, face_centers, closed, ""


def _loop_of(obj, settings):
    """恢复环采样器与 seam 顶点；失败返回 (None, None, None, 提示)。

    编辑模式下必须对 bmesh 校验：未提交的改动（删点、移点）不在 mesh.vertices 里，
    对后者校验会漏判失效。

    索引只在生成的那一刻有意义：编辑模式下 bmesh 的索引表随每次取用重建
    （尤其是别处有物体增删几何之后），记录的索引未必还对应同一个顶点。
    所以环顶点的身份按**坐标**认：返回的 seam 是坐标吻合的顶点当前的索引。
    返回 (loop, seam_indices, normals, 提示)。
    """
    import json
    try:
        data = json.loads(settings.loop_data)
    except (AttributeError, ValueError):
        return None, None, None, "环记录缺失，请解除关联后重新生成"
    indices, points = data["indices"], data["points"]
    closed = data.get("closed", True)      # 旧记录没有这个字段：那时只能闭合环
    me = obj.data

    in_edit = obj.mode == 'EDIT'
    bm = bmesh.from_edit_mesh(me) if in_edit else bmesh.new()
    if not in_edit:
        bm.from_mesh(me)
    bm.verts.ensure_lookup_table()

    # 按坐标认顶点：记录的每个环点必须能在当前网格里找到坐标一致的顶点。
    # 环点顺序保持记录顺序；找不到即判定失效（环被移动/删除）。
    # 用精确键（6 位小数）查表，O(n+m)；用户动过环点就应判失效，不做容差糊弄。
    lookup = {}
    for v in bm.verts:
        lookup.setdefault((round(v.co.x, 6), round(v.co.y, 6), round(v.co.z, 6)), v)
    seam, normals, face_centers = [], [], []
    for co in points:
        v = lookup.get((round(co[0], 6), round(co[1], 6), round(co[2], 6)))
        if v is None:
            if not in_edit:
                bm.free()
            return None, None, None, "原网格顶点位置已变化，褶边关联失效；请解除后重新生成"
        seam.append(v.index)
        fs = v.link_faces
        normals.append([tuple(f.normal) for f in fs] or [(0.0, 0.0, 1.0)])
        face_centers.append([tuple(f.calc_center_median()) for f in fs])
    if not in_edit:
        bm.free()
    tangents, drops = loop_frames(points, normals, closed=closed,
                                  face_centers=face_centers)
    return BoundaryLoop(points, tangents, drops, closed=closed), seam, normals, ""


def delete_frill_geometry(obj, settings):
    """把这条褶边的几何从网格里删掉，还原成生成前的原网格。返回 (ok, 提示)。

    用生成时记录的原网格顶点坐标集合判别：不在集合里的顶点就是褶边的，
    它们参与的面整体删掉。原网格（含焊死的环）一个顶点都不动。
    编辑模式与物体模式都支持。
    """
    import json
    try:
        orig_keys = set(tuple(co) for co in json.loads(settings.loop_data).get("orig", []))
    except (AttributeError, ValueError):
        return False, "环记录缺失，无法定位这条褶边的几何"
    if not orig_keys:
        return False, "环记录里没有原网格顶点信息，无法删除"

    me = obj.data
    in_edit = obj.mode == 'EDIT'
    bm = bmesh.from_edit_mesh(me) if in_edit else bmesh.new()
    if not in_edit:
        bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bm.verts.ensure_lookup_table()

    def is_frill(v):
        return tuple(round(c, 6) for c in v.co) not in orig_keys

    faces = [f for f in bm.faces if any(is_frill(v) for v in f.verts)]
    for f in faces:
        bm.faces.remove(f)
    bm.verts.ensure_lookup_table()
    for v in [v for v in bm.verts if is_frill(v)]:
        bm.verts.remove(v)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.normal_update()

    if in_edit:
        bmesh.update_edit_mesh(me)
    else:
        bm.to_mesh(me)
        bm.free()
        me.update()
    return True, ""


def clear_frill_state(settings):
    """把参数组恢复成“没有关联中的褶边”。

    故意**保留 loop_data**：里面有原网格顶点的坐标集合（orig），是识别“网格里
    哪些几何属于褶边”的唯一依据。解除关联后旧褶边还留在网格里，如果连 orig
    一起清了，下次生成时就会把旧褶边当成原网格的一部分，叠出新的一层。
    add_frill 会先用这份记录清掉残留褶边，再记新的。
    """
    with live.suspended():
        settings.is_generated = False
        settings.rebuild_error = ""
        settings.vertex_base = 0
        settings.expected_count = 0


def has_leftover_frill(obj, settings):
    """网格里是否还留着上次生成、现在已经解除关联的褶边几何。"""
    import json
    try:
        orig = json.loads(settings.loop_data).get("orig", [])
    except (AttributeError, ValueError):
        return False
    if not orig:
        return False
    orig_keys = set(tuple(co) for co in orig)
    me = obj.data
    in_edit = obj.mode == 'EDIT'
    bm = bmesh.from_edit_mesh(me) if in_edit else bmesh.new()
    if not in_edit:
        bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    leftover = any(tuple(round(c, 6) for c in v.co) not in orig_keys for v in bm.verts)
    if not in_edit:
        bm.free()
    return leftover


def regenerate(obj):
    """按物体上存的参数重挂褶边：bmesh 增量，原网格一字不动。

    编辑模式与物体模式都支持（live.rebuild 的模式限制在这里不适用：
    bmesh.update_edit_mesh 是官方的编辑模式更新路径）。
    """
    settings = getattr(obj, SETTINGS)
    if not settings.is_generated:
        return False
    loop, seam, _normals, error = _loop_of(obj, settings)
    if loop is None:
        settings.rebuild_error = error
        return False

    params = FrillParams()
    for name in FrillParams.__slots__:
        setattr(params, name, getattr(settings, name))

    n_loop = len(loop)
    closed = getattr(loop, 'closed', True)
    total = frill_math.count_new_vertices(params, n_loop, closed)
    if total > VERTEX_LIMIT:
        settings.rebuild_error = f"新增顶点数约 {total:,}，超过上限 {VERTEX_LIMIT:,}，没有重挂"
        return False

    # 周期数上限随细分倍数变：先在参数对象上算（settings 里存的是用户填的值）
    params.waves_big = max(1, min(int(params.waves_big), n_loop))
    params.waves_small = min(max(0, int(params.waves_small)), 2 * n_loop)
    ratio = frill_math.effective_ratio(params, closed)
    big_max, small_max = frill_math.wave_limits(n_loop, ratio)

    # 压回周期数：必须挂在 suspended 里，否则这次赋值又会触发 _changed 递归
    with live.suspended():
        if int(settings.waves_big) != min(int(settings.waves_big), big_max):
            settings.waves_big = min(int(settings.waves_big), big_max)
        if int(settings.waves_small) != min(int(settings.waves_small), small_max):
            settings.waves_small = min(int(settings.waves_small), small_max)
    params.waves_big = min(params.waves_big, big_max)
    params.waves_small = min(params.waves_small, small_max)

    rng = random.Random(int(params.seed))
    me = obj.data
    in_edit = obj.mode == 'EDIT'
    bm = bmesh.from_edit_mesh(me) if in_edit else bmesh.new()
    if not in_edit:
        bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bm.verts.ensure_lookup_table()

    # 顶点数校验：两次重挂之间用户若加/删了几何，顶点数会变。此时不能按
    # “索引 >= vertex_base”删——那会把用户新加的几何当成褶边删掉（静默丢数据）。
    if settings.expected_count and len(bm.verts) != settings.expected_count:
        settings.rebuild_error = (
            "原网格的顶点数已变化（加过或删过几何），为免误删不重挂；"
            "请解除关联后重新生成")
        if not in_edit:
            bm.free()
        return False

    # 删旧褶边：按“坐标是否属于原网格”判别，不含任何索引假设。
    # 首次生成时记下了原网格所有顶点的坐标；不在这个集合里的顶点就是褶边的，
    # 它们参与的面就是旧褶边面。原网格顶点（含 seam）一个都不动。
    seam_verts = [bm.verts[i] for i in seam]
    base = settings.vertex_base
    import json
    orig_keys = set(tuple(co) for co in json.loads(settings.loop_data).get("orig", []))
    def is_frill_vert(v):
        return tuple(round(c, 6) for c in v.co) not in orig_keys
    old_faces = [f for f in bm.faces if any(is_frill_vert(v) for v in f.verts)]
    for f in old_faces:
        bm.faces.remove(f)
    bm.verts.ensure_lookup_table()
    for v in [v for v in bm.verts if is_frill_vert(v)]:
        bm.verts.remove(v)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    info = {}
    new_verts, faces = frill_math.build_frill(loop, params, seam, base, rng, info)
    if len(new_verts) != total:
        settings.rebuild_error = "顶点数估算与生成不符，请解除后重新生成"
        if not in_edit:
            bm.free()
        return False

    # 挂新面：新顶点按 base 起编号建出来，面引用 seam_verts 与新顶点
    new_bm_verts = []
    for co in new_verts:
        new_bm_verts.append(bm.verts.new(co))
    bm.verts.ensure_lookup_table()
    for f in faces:
        verts = [bm.verts[i] if i < base else new_bm_verts[i - base] for i in f]
        try:
            bm.faces.new(verts)
        except ValueError:
            pass                    # 首圈焊接面在环点数=1 级时可能重复，跳过

    # 建完面必须刷新法线：bmesh 新建面的法线初值是零向量，不刷新的话
    # 编辑模式下这些面全黑（Blender 退出编辑模式时才会重算，所以看起来"一退出就恢复"）
    bm.normal_update()
    bm.faces.ensure_lookup_table()

    # 平滑着色：只对褶边面。判别和删除一样按坐标，不用索引（索引随取用重排）
    for f in bm.faces:
        if any(is_frill_vert(v) for v in f.verts):
            f.smooth = params.smooth_shade

    if in_edit:
        bmesh.update_edit_mesh(me)
    else:
        bm.to_mesh(me)
        bm.free()
        me.update()
    settings.expected_count = base + total
    settings.rebuild_error = ""
    return True


class MESHGEN_OT_add_frill(Operator):
    """从选中的边生成焊进原网格的褶边"""
    bl_idname = "meshgen.add_frill"
    bl_label = "边界褶边"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = frill_props()

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        t0 = time.perf_counter()
        obj = context.edit_object
        if obj is None or obj.type != 'MESH' or context.mode != 'EDIT_MESH':
            self.report({'ERROR'}, "请在网格物体的编辑模式下选中一段连续的边")
            return {'CANCELLED'}
        settings = getattr(obj, SETTINGS)

        # 该物体上已有一条关联中的褶边：先生成新的会把参数组覆盖——按用户的
        # 顺序生成工作流，这里直接拒绝，提示先解除
        if settings.is_generated:
            self.report({'ERROR'}, "这个物体上已有一条关联中的褶边；请先解除关联（或继续调它的参数），"
                                   "定型后再生成下一条")
            return {'CANCELLED'}

        # 如果物体本身是本插件的其他生成器（海螺/整裙），先解除它的参数关联，
        # 之后调参重建才不会抹掉刚挂的褶边
        from . import live, panels
        if live.settings_attr(obj, *panels._ATTRS) is not None:
            live.detach(obj, *panels._ATTRS)
            self.report({'INFO'}, "已解除该物体的生成器参数关联（避免整块重建抹掉褶边）")

        # 物体上残留着上次生成、后来解除关联的褶边几何：先把它删掉。
        # 否则下一步记录 orig 时会把旧褶边当成原网格，新褶边叠在旧褶边之上。
        if has_leftover_frill(obj, settings):
            ok, error = delete_frill_geometry(obj, settings)
            if not ok:
                self.report({'ERROR'}, "清理上次的褶边失败：" + error)
                return {'CANCELLED'}
            self.report({'INFO'}, "已清理网格里上次残留的褶边几何")

        # 读边界必须放在清理之后：清理会删面删点，之前记下的顶点索引就失效了
        ok, indices, points, normals, face_centers, closed, error = read_boundary_loop(context)
        if not ok:
            self.report({'ERROR'}, error)
            return {'CANCELLED'}

        # 把算子参数存到物体上并记录边界。同时记下原网格全部顶点的坐标：
        # 重挂时靠“坐标是否属于原网格”判别要删的褶边，不依赖顶点索引
        # （编辑模式 bmesh 索引随取用重排，索引快照不可靠）。
        import bmesh as _bmesh
        import json
        bm = _bmesh.from_edit_mesh(obj.data)
        orig = [tuple(round(c, 6) for c in v.co) for v in bm.verts]
        for name in FrillParams.__slots__:
            setattr(settings, name, getattr(self, name))
        settings.vertex_base = len(bm.verts)
        settings.loop_data = json.dumps({"indices": indices, "points": points,
                                         "closed": closed, "orig": orig})
        settings.is_generated = True

        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            settings.is_generated = False
            settings.loop_data = ""
            self.report({'ERROR'}, "褶边没有生成：" + error)
            return {'CANCELLED'}

        ms = (time.perf_counter() - t0) * 1000
        kind = "循环边" if closed else "连续边（两端自由）"
        self.report({'INFO'}, f"褶边已焊接到选中的{kind}：{len(indices)} 个端点，"
                              f"耗时 {ms:.0f} ms；N 面板里可实时调参")
        return {'FINISHED'}


def _changed(self, context):
    regenerate(self.id_data)


class FrillSettings(PropertyGroup):
    """存在物体上的边界褶边参数。"""

    __annotations__ = {**frill_props(update=_changed), **_internal_props()}


def draw_params(layout, s, n_loop, closed=True):
    """参数控件。n_loop 是边界点数，用于显示周期上限。"""
    layout.label(text="褶边", icon='MOD_SIMPLEDEFORM')
    layout.prop(s, "ruffle_width")
    layout.prop(s, "flare_edge")
    row = layout.row(align=True)
    row.prop(s, "levels")
    row.prop(s, "rows_per_level")
    layout.prop(s, "row_bias")
    layout.prop(s, "transition")
    if closed:
        layout.prop(s, "subdiv")
        style = frill_math.effective_style(s, closed)
        ratio = frill_math.effective_ratio(s, closed)
        if style == TRANSITION_QUAD and int(s.subdiv) > 2:
            layout.label(text="全四边只能用 2 倍；用 3 倍以上请选「三角 + 四边」", icon='INFO')
        elif style == TRANSITION_QUAD and n_loop % 2:
            layout.label(text=f"边界有 {n_loop} 个点（奇数），全四边需要偶数，"
                              f"实际按三角 + 四边生成", icon='INFO')
    else:
        layout.label(text="开口链：两端自由，过渡带固定为三角 + 四边", icon='INFO')
        layout.prop(s, "subdiv")

    layout.separator()
    layout.label(text="波浪", icon='RNDCURVE')
    row = layout.row(align=True)
    row.prop(s, "waves_big")
    row.prop(s, "amp_big")
    layout.prop(s, "peak_width")
    layout.prop(s, "crease_smooth")
    layout.prop(s, "big_power")
    layout.prop(s, "phase_big")
    row = layout.row(align=True)
    row.prop(s, "waves_small")
    row.prop(s, "amp_small")
    if s.waves_small > 0:
        layout.prop(s, "phase_small")
        if s.levels < 2:
            layout.label(text="小波只出现在第二次细分之后，请把细分级数调到 2 以上", icon='INFO')
    ratio = frill_math.effective_ratio(s, closed)
    big_max, small_max = frill_math.wave_limits(n_loop, ratio)
    layout.label(text="上限：大周期 {}，小周期 {}（每级 {} 倍细分）".format(
        big_max, small_max, ratio), icon='INFO')
    row = layout.row(align=True)
    row.prop(s, "jitter")
    if s.jitter > 0.0:
        row.prop(s, "seed")

    layout.separator()
    row = layout.row(align=True)
    row.prop(s, "smooth_shade")


def register():
    bpy.utils.register_class(FrillSettings)
    bpy.types.Object.meshgen_frill = PointerProperty(type=FrillSettings)
    bpy.utils.register_class(MESHGEN_OT_add_frill)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_frill)
    del bpy.types.Object.meshgen_frill
    bpy.utils.unregister_class(FrillSettings)
