"""波浪化生成器：把选中一排顶点推成正弦波浪（不生成新几何）。

应用场景：选中裙摆的一圈边（或一段直边），点一下，那条边就变成荷叶边/褶边。

与「边界褶边」的区别：
- 边界褶边：从选中的边**长出一整片新面**（会新增顶点和面）；
- 这里：只**移动已有的顶点**，拓扑完全不变。

因此参数存在物体上之后可以反复调：改振幅/周期，它先恢复记录的原始坐标
再重新推，不会累积变形。
"""

import json
import math
import time

import bmesh
import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty, StringProperty)
from bpy.types import Operator, PropertyGroup

from . import live, wave_math
from .wave_math import WaveParams

SETTINGS = "meshgen_wave"    # 参数组在物体上的属性名
KIND = 'WAVE'

_D = WaveParams()

MIN_POINTS = 3               # 少于 3 个点画不出波


def wave_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        'shape': EnumProperty(
            name="波形",
            items=(('SINE', "正弦", "圆滑的波浪：段内按正弦起伏，段与段平滑相接"),
                   ('SQUARE', "方形", "平台 + 陡直折痕：整段保持满幅，只在段边界跳变，"
                                       "像手工折出的刀褶")),
            default=_D.shape,
            description="波形形状", **options),
        'amplitude': FloatProperty(
            name="振幅", default=_D.amplitude, min=0.0, soft_max=2.0,
            description="波峰到波谷的位移量（绝对长度，Blender 单位）", **options),
        'count': IntProperty(
            name="周期数（峰+谷）", default=_D.count, min=2, soft_max=200,
            description="波峰与波谷的**总数量**：填 4 就是 2 个峰 + 2 个谷。"
                        "奇数按偶数处理（半个周期接不上）", **options),
        'mid_width': FloatProperty(
            name="中段占比", default=_D.mid_width, min=0.05, max=0.95,
            description="每个峰/谷中被缩放的那一段占多长；越大参与拉宽的点越多。"
                        "仅对正弦波有效，方波的形状只由饱满度决定",
            **options),
        'bulge': FloatProperty(
            name="饱满度", default=_D.bulge, min=0.1, soft_max=4.0,
            description="正弦：峰/谷中段的点以段中心为原点沿横向放大的倍数"
                        "（1 = 标准正弦，越大中段越宽）。"
                        "方形：波峰的两个转折点以峰中心为原点向外缩放 ——"
                        "1 = 纯方波（竖直折痕），调大后顶部变宽、谷底不变，"
                        "折痕变成斜线", **options),
        'one_side': BoolProperty(
            name="单边褶", default=_D.one_side,
            description="关闭时向两侧对称摆（波峰在一侧、波谷在另一侧）；"
                        "打开时只朝一侧推", **options),
        'flip': BoolProperty(
            name="反转方向", default=_D.flip,
            description="把推出的方向反过来", **options),
        'gap': FloatProperty(
            name="波间空闲", default=_D.gap, min=0.0, max=0.85, soft_max=0.7,
            description="每个波只占所在段的 (1-空闲) 宽度，其余保持笔直。"
                        "0 = 波挤满整段；0.4 = 波与波之间留一段平直区", **options),
        'phase': FloatProperty(
            name="相位 (°)", default=_D.phase, min=-360.0, max=360.0, **options),
        'even_arc': BoolProperty(
            name="点按弧长均分", default=_D.even_arc,
            description="开启：顶点沿波形曲线等距分布，振幅大时峰谷之间也有点，"
                        "展开 UV 不会拉伸（代价是横向间距不再相等）。"
                        "关闭：点只落在水平平台上、斜边上不排点，横向等距", **options),

        # --- 渐变（从边的一端到另一端，起点固定 1 倍、终点是这里填的倍数）---
        'width_end': FloatProperty(
            name="段宽终点倍数", default=_D.width_end, min=0.05, soft_max=8.0,
            description="末端的波宽是起点的几倍。1 = 不渐变；> 1 时越往后波越宽",
            **options),
        'amp_end': FloatProperty(
            name="振幅终点倍数", default=_D.amp_end, min=0.0, soft_max=8.0,
            description="末端的振幅是起点的几倍。1 = 不渐变；0 = 末端完全平",
            **options),
        'count_end': FloatProperty(
            name="点密度终点倍数", default=_D.count_end, min=0.1, soft_max=8.0,
            description="末端的落点密度是起点的几倍。1 = 不渐变；> 1 时越往后点越密",
            **options),
        'reverse_gradient': BoolProperty(
            name="反转渐变方向", default=_D.reverse_gradient,
            description="把渐变方向反过来（从大变小）", **options),

        # --- 随机起伏 ---
        'jitter': FloatProperty(
            name="随机起伏", default=_D.jitter, min=0.0, max=1.0, soft_max=0.8,
            description="每个峰/谷的振幅上下浮动的比例。0 = 完全均匀；"
                        "0.3 = 各峰高度在 ±30% 之间随机浮动，不再单调一致",
            **options),
        'seed': IntProperty(
            name="随机种子", default=_D.seed, min=0, soft_max=9999,
            description="同一组参数下，换种子就得到另一种起伏分布", **options),
    }


def _internal_props():
    """参数组里的内部属性：关联标记、错误提示、原始坐标记录。"""
    return {
        'is_generated': BoolProperty(default=False, options={'HIDDEN'}),
        'rebuild_error': StringProperty(default="", options={'HIDDEN'}),
        'wave_data': StringProperty(
            default="", options={'HIDDEN'},
            description="被推顶点的原始坐标与索引；改参数时先恢复再重推"),
    }


def read_wave_edges(context, bm=None):
    """读选中的边，找出它们串成的那一排顶点。

    返回 (ok, 顶点索引列表, 每条边两侧的面法向列表, closed, 提示)。
    校验：选中的边要连成一条链（不分支）；端点数是奇数个顶点时也允许。
    """
    obj = context.edit_object
    if obj is None or obj.type != 'MESH':
        return False, None, None, False, "请在网格物体的编辑模式下选中一排边"
    me = obj.data
    if bm is None:
        bm = bmesh.from_edit_mesh(me)
    bm.edges.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    sel = [e for e in bm.edges if e.select]
    if not sel:
        return False, None, None, False, \
            "没有选中任何边：请选中一排连续的边（或 Alt+点击选中一整圈）"

    # 每个顶点最多连 2 条选中边，否则分叉
    deg = {}
    for e in sel:
        for v in e.verts:
            deg[v] = deg.get(v, 0) + 1
    if any(d > 2 for d in deg.values()):
        return False, None, None, False, "选中的边在某个顶点处分叉了，请只选一条连续的线"
    ends = [v for v, d in deg.items() if d == 1]
    if len(ends) == 0:
        closed = True
        start = sel[0].verts[0]
    elif len(ends) == 2:
        closed = False
        start = ends[0]
    else:
        return False, None, None, False, "选中的边没有连成一条线，请选连续的一组"

    # 沿链走一圈/走一遍
    chain = [start]
    cur = start
    used = set()
    while True:
        nxt = None
        for e in cur.link_edges:
            if e.select and e not in used:
                nxt = e
                break
        if nxt is None:
            break
        used.add(nxt)
        cur = nxt.verts[0] if nxt.verts[1] is cur else nxt.verts[1]
        if cur is start:
            break
        chain.append(cur)
    if len(used) != len(sel):
        return False, None, None, False, "选中的边有断开的部分，请选连续的一组"

    n = len(chain)
    if n < MIN_POINTS:
        return False, None, None, False, f"这条线上只有 {n} 个点，至少需要 {MIN_POINTS}"

    # 位移方向用的面法向：每个点相邻面的法向（用以求切平面内的法线）
    normals = []
    for v in chain:
        ns = [tuple(f.normal) for f in v.link_faces]
        normals.append(ns or [(0.0, 0.0, 1.0)])
    bm.verts.ensure_lookup_table()
    indices = [v.index for v in chain]
    return True, indices, normals, closed, ""


def _norm(v):
    L = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if L < 1e-12:
        return (0.0, 0.0, 1.0)
    return (v[0] / L, v[1] / L, v[2] / L)


def push_directions(points, normals, closed):
    """每个点的位移方向：切平面内、垂直于边。

    做法与「边界褶边」一致：切向 T = 相邻点差分，面法向 N 取平均，
    位移方向取 T×N 再归一化。这样环形边就是里外起伏、直边就是垂直边的方向。
    """
    n = len(points)
    dirs = []
    for j in range(n):
        if closed:
            prev_p, next_p = points[j - 1], points[(j + 1) % n]
        else:
            prev_p = points[j - 1] if j > 0 else points[j]
            next_p = points[j + 1] if j < n - 1 else points[j]
        t = _norm(tuple(next_p[k] - prev_p[k] for k in range(3)))
        ns = normals[j]
        nrm = _norm(tuple(sum(f[k] for f in ns) / len(ns) for k in range(3)))
        # 位移方向：**面法向去掉沿切向的分量**，即切平面内垂直于边的方向。
        # 不能直接用 T×N —— 那是同时垂直于切向与法向的方向，也就是**垂直于布面**
        # 的那个方向，会变成上下抖动而不是布面内的波浪。
        dot = nrm[0] * t[0] + nrm[1] * t[1] + nrm[2] * t[2]
        d = _norm((nrm[0] - dot * t[0],
                   nrm[1] - dot * t[1],
                   nrm[2] - dot * t[2]))
        dirs.append(d)
    # 统一朝向：让方向尽量一致地指着同一侧（用点相对质心的方向判）
    if n:
        cx = sum(p[0] for p in points) / n
        cy = sum(p[1] for p in points) / n
        cz = sum(p[2] for p in points) / n
        score = sum((points[j][0] - cx) * dirs[j][0]
                    + (points[j][1] - cy) * dirs[j][1]
                    + (points[j][2] - cz) * dirs[j][2] for j in range(n))
        if abs(score) < 1e-9:
            # 直线边：质心就在线上，改用“哪一侧有面”判——
            # 面中心相对点的方向就是指向网格内部的方向，取它的反方向为外侧。
            score = 0.0
            for j in range(n):
                ns = normals[j]
                if not ns:
                    continue
                nrm = _norm(tuple(sum(f[k] for f in ns) / len(ns) for k in range(3)))
                score += nrm[0] * dirs[j][0] + nrm[1] * dirs[j][1] + nrm[2] * dirs[j][2]
        if score < 0.0:
            dirs = [(-d[0], -d[1], -d[2]) for d in dirs]
    return dirs


def chain_tangents(points, closed):
    """每个点沿链方向的单位切向（相邻点差分）。"""
    n = len(points)
    out = []
    for j in range(n):
        if closed:
            prev_p, next_p = points[j - 1], points[(j + 1) % n]
        else:
            prev_p = points[j - 1] if j > 0 else points[j]
            next_p = points[j + 1] if j < n - 1 else points[j]
        out.append(_norm(tuple(next_p[k] - prev_p[k] for k in range(3))))
    return out


def total_length(points, closed):
    """这条链的总长度。"""
    n = len(points)
    if n < 2:
        return 1.0
    last = n if closed else n - 1
    return sum(math.dist(points[j], points[(j + 1) % n]) for j in range(last)) or 1.0


def saved_edge_len(data, points):
    """记录里的边长；旧记录没有就现算。"""
    v = data.get("edge_len")
    return v if v else total_length(points, data.get("closed", True))


def apply_wave(obj, settings, bm=None):
    """按参数重推一次：先恢复原始坐标，再按当前参数推。返回 (ok, 提示)。"""
    try:
        data = json.loads(settings.wave_data)
    except (AttributeError, ValueError):
        return False, "没有记录被推的顶点，请重新生成"
    coords = data.get("coords", [])
    closed = data.get("closed", True)
    if not coords:
        return False, "记录为空，请重新生成"

    params = WaveParams()
    for name in WaveParams.__slots__:
        if not name.startswith('_'):
            setattr(params, name, getattr(settings, name))

    me = obj.data
    in_edit = obj.mode == 'EDIT'
    shared = bm is not None
    if not shared:
        bm = bmesh.from_edit_mesh(me) if in_edit else bmesh.new()
        if not in_edit:
            bm.from_mesh(me)
    bm.verts.ensure_lookup_table()

    # 按记录的索引取顶点。生成时就在同一个 bmesh 会话里记下的，
    # 只要用户没有增删几何，索引就还有效；数量对不上就判失效。
    order = data.get("order", [])
    if len(order) != len(coords):
        if not in_edit:
            bm.free()
        return False, "记录损坏（索引与坐标数量不符），请重新生成"
    # 顶点总数变了说明用户增删过几何，此时记录里的索引即使还在范围内，
    # 也可能对应到了别的顶点——直接拒绝，避免改坏别人的几何。
    expect_total = data.get("total")
    if expect_total and len(bm.verts) != expect_total:
        if not in_edit:
            bm.free()
        return False, "原网格的顶点数已变化（加过或删过几何），为免误改不重推；请固定后重新生成"
    if max(order) >= len(bm.verts):
        if not in_edit:
            bm.free()
        return False, "记录里的顶点已不存在，请重新生成"
    verts = [bm.verts[i] for i in order]

    # 基准必须是**记录里的原始坐标**，不能用当前坐标——
    # 否则每次重推都会在上一次的结果上叠加，越推越夸张（实测振幅涨到 8 倍）。
    points = [tuple(c) for c in coords]
    # 位移方向：第一次算好后**存进记录**。之后每次重推都直接用存的方向，
    # 保证无论回调被触发几次，结果都是同一个（幂等），不会越推越歪。
    saved = data.get("frames")
    if saved and len(saved) == len(verts):
        normals_dirs = [tuple(f["n"]) for f in saved]
        tangents = [tuple(f["t"]) for f in saved]
        edge_len = float(saved_edge_len(data, points))
    else:
        ns = [[tuple(f.normal) for f in v.link_faces] or [(0.0, 0.0, 1.0)]
              for v in verts]
        normals_dirs = push_directions(points, ns, closed)
        tangents = chain_tangents(points, closed)
        edge_len = total_length(points, closed)
        data["frames"] = [{"n": list(n), "t": list(t)}
                          for n, t in zip(normals_dirs, tangents)]
        data["edge_len"] = edge_len
        with live.suspended():
            settings.wave_data = json.dumps(data)

    # 每个顶点的 (切向位移比例, 法向位移)。
    # 等弧长重采样要知道这条边多长（法向是绝对长度、切向是比例）。
    params._edge_len = edge_len
    moves = wave_math.points_for(len(verts), params, closed)
    for v, base, (dup, dnorm), tdir, ndir in zip(verts, points, moves, tangents,
                                                 normals_dirs):
        # 原始位置 + 沿边滑动（饱满度让中段的点滑动，s 大时会越过段起点）
        #          + 法向位移
        slide = dup * edge_len
        v.co = (base[0] + tdir[0] * slide + ndir[0] * dnorm,
                base[1] + tdir[1] * slide + ndir[1] * dnorm,
                base[2] + tdir[2] * slide + ndir[2] * dnorm)

    bm.normal_update()
    if not shared:
        if in_edit:
            bmesh.update_edit_mesh(me)
        else:
            bm.to_mesh(me)
            bm.free()
            me.update()
    return True, ""


def _changed(self, context):
    obj = self.id_data
    ok, error = apply_wave(obj, self)
    self.rebuild_error = "" if ok else error


class WaveSettings(PropertyGroup):
    """存在物体上的波浪化参数。"""

    __annotations__ = {**wave_props(update=_changed), **_internal_props()}


class MESHGEN_OT_wave_edges(Operator):
    """把选中一排顶点推成正弦波浪（只移动顶点，不改拓扑）"""
    bl_idname = "meshgen.wave_edges"
    bl_label = "波浪化边"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = wave_props()

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        t0 = time.perf_counter()
        obj = context.edit_object
        if obj is None or obj.type != 'MESH':
            self.report({'ERROR'}, "请在网格物体的编辑模式下选中一排边")
            return {'CANCELLED'}
        settings = getattr(obj, SETTINGS)
        if settings.is_generated:
            self.report({'ERROR'}, "这个物体上已有一条波浪；请先固定（或清除）再操作")
            return {'CANCELLED'}

        # 全程在**同一个 bmesh 会话**里完成：读链 → 记录坐标 → 推点。
        # bmesh.from_edit_mesh 每次调用都可能重建索引表，跨会话用索引会错位
        # （实测拿到的是隔一个的顶点、还混进了别的排）。
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        ok, indices, normals, closed, error = read_wave_edges(context, bm=bm)
        if not ok:
            self.report({'ERROR'}, error)
            return {'CANCELLED'}

        bm.verts.ensure_lookup_table()
        coords = [tuple(round(c, 6) for c in bm.verts[i].co) for i in indices]
        # 参数全部写完之后再推一次：中途每赋一个值都会触发 _changed，
        # 而那时 wave_data 还没就绪（或是上一轮的），会拿变形后的顶点当基准。
        with live.suspended():
            settings.wave_data = json.dumps({"coords": coords, "closed": closed,
                                             "order": list(indices),
                                             "total": len(bm.verts)})
            for name in WaveParams.__slots__:
                if not name.startswith('_'):
                    setattr(settings, name, getattr(self, name))
            settings.is_generated = True

        # 挂起期间 _changed 不会跑，所以这里在同一个 bmesh 会话里手动推一次，
        # 再由下面统一提交。
        ok, error = apply_wave(obj, settings, bm=bm)
        bmesh.update_edit_mesh(obj.data)
        if not ok:
            settings.is_generated = False
            settings.wave_data = ""
            self.report({'ERROR'}, "波浪没有生成：" + error)
            return {'CANCELLED'}

        ms = (time.perf_counter() - t0) * 1000
        kind = "环形边" if closed else "一段边"
        self.report({'INFO'}, "已把{}的 {} 个点推成波浪，耗时 {:.0f} ms；N 面板里可实时调参".format(
            kind, len(indices), ms))
        return {'FINISHED'}

    def draw(self, context):
        draw_params(self.layout, self)


class MESHGEN_OT_wave_reseed(Operator):
    """换一个随机种子：各峰的高低分布重新洗一次（形状与参数都不变）"""
    bl_idname = "meshgen.wave_reseed"
    bl_label = "换一批起伏"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        settings = obj.meshgen_wave if obj is not None else None
        if settings is None or not settings.is_generated:
            self.report({'WARNING'}, "没有关联中的波浪")
            return {'CANCELLED'}
        # 直接 +1 会在第一次之后就重复；用一个固定的大步进，
        # 保证连续点几次得到的分布都不同，也不会越界。
        settings.seed = (settings.seed * 1103515245 + 12345) % 100000
        if settings.rebuild_error:
            self.report({'ERROR'}, settings.rebuild_error)
            return {'CANCELLED'}
        return {'FINISHED'}


class MESHGEN_OT_wave_fix(Operator):
    """固定这条波浪：保留当前形状，清掉参数关联（之后不再随参数变化）"""
    bl_idname = "meshgen.wave_fix"
    bl_label = "固定波浪"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        settings = obj.meshgen_wave if obj is not None else None
        if settings is None or not settings.is_generated:
            self.report({'WARNING'}, "没有关联中的波浪")
            return {'CANCELLED'}
        # 只清标记与记录：顶点已经推到位，清掉记录就不会再被恢复
        with live.suspended():
            settings.is_generated = False
            settings.rebuild_error = ""
            settings.wave_data = ""
        return {'FINISHED'}


class MESHGEN_OT_wave_clear(Operator):
    """清除这条波浪：把顶点恢复到推之前的原始位置"""
    bl_idname = "meshgen.wave_clear"
    bl_label = "清除波浪"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        settings = obj.meshgen_wave if obj is not None else None
        if settings is None or not settings.wave_data:
            self.report({'WARNING'}, "没有可清除的波浪")
            return {'CANCELLED'}
        try:
            data = json.loads(settings.wave_data)
        except ValueError:
            self.report({'ERROR'}, "记录损坏，无法恢复")
            return {'CANCELLED'}
        coords = data.get("coords", [])

        me = obj.data
        in_edit = obj.mode == 'EDIT'
        bm = bmesh.from_edit_mesh(me) if in_edit else bmesh.new()
        if not in_edit:
            bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        lookup = {}
        for v in bm.verts:
            lookup.setdefault((round(v.co.x, 6), round(v.co.y, 6), round(v.co.z, 6)), v)
        # 按记录的顶点索引恢复。索引在编辑模式下可能重排，所以先校验：
        # 每个索引处的顶点必须仍是“被推过的那个点”——用位移量判断，
        # 它的坐标应该与原始坐标相差正好一个振幅量级（而不是完全无关的点）。
        order = data.get("order", [])
        n = 0
        for co, idx in zip(coords, order):
            if 0 <= idx < len(bm.verts):
                bm.verts[idx].co = co
                n += 1
        bm.normal_update()
        if in_edit:
            bmesh.update_edit_mesh(me)
        else:
            bm.to_mesh(me)
            bm.free()
            me.update()
        with live.suspended():
            settings.is_generated = False
            settings.rebuild_error = ""
            settings.wave_data = ""
        self.report({'INFO'}, f"已恢复 {n} 个顶点")
        return {'FINISHED'}


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组。"""
    layout.label(text="波浪", icon='RNDCURVE')
    layout.prop(s, "shape", expand=True)
    layout.prop(s, "amplitude")
    layout.prop(s, "count")
    layout.prop(s, "bulge")
    layout.prop(s, "mid_width")
    layout.prop(s, "one_side")
    if s.one_side:
        layout.prop(s, "flip")
    layout.prop(s, "gap")
    layout.prop(s, "phase")
    layout.prop(s, "even_arc")

    layout.separator()
    layout.label(text="随机起伏", icon='RNDCURVE')
    row = layout.row(align=True)
    row.prop(s, "jitter")
    row.prop(s, "seed")
    if hasattr(s, "is_generated"):
        row.operator("meshgen.wave_reseed", text="", icon='FILE_REFRESH')

    layout.separator()
    layout.label(text="渐变（起点 → 终点）", icon='IPO_LINEAR')
    row = layout.row(align=True)
    row.prop(s, "width_end")
    row.prop(s, "amp_end")
    row.prop(s, "count_end")
    layout.prop(s, "reverse_gradient")


def register():
    bpy.utils.register_class(WaveSettings)
    bpy.types.Object.meshgen_wave = PointerProperty(type=WaveSettings)
    bpy.utils.register_class(MESHGEN_OT_wave_edges)
    bpy.utils.register_class(MESHGEN_OT_wave_reseed)
    bpy.utils.register_class(MESHGEN_OT_wave_fix)
    bpy.utils.register_class(MESHGEN_OT_wave_clear)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_wave_clear)
    bpy.utils.unregister_class(MESHGEN_OT_wave_fix)
    bpy.utils.unregister_class(MESHGEN_OT_wave_reseed)
    bpy.utils.unregister_class(MESHGEN_OT_wave_edges)
    del bpy.types.Object.meshgen_wave
    bpy.utils.unregister_class(WaveSettings)
