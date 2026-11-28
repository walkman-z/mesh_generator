"""褶边裙子生成器。

- 算子 meshgen.add_ruffle_skirt：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 SkirtSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 skirt_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty)
from bpy.types import Operator, PropertyGroup

from . import live, ruffle_math, skirt_presets
from .ruffle_math import RuffleParams, TRANSITION_QUAD, TRANSITION_TRI

SETTINGS = "meshgen_skirt"   # 参数组在物体上的属性名
KIND = 'SKIRT'

_D = RuffleParams()

# 套用预设时保持当前值的参数：裙身尺寸与轮廓、细分、过渡带拓扑、缝线角度的来源、显示。
# 褶边和波浪的形状参数回到默认值，再写入预设列出的项，这样预设的结果是确定的。
PRESET_KEEP = ("waist_radius", "hem_radius", "skirt_length", "waistband_height",
               "flare_power", "body_rows", "base_segments", "transition",
               "seam_follow_body", "scale", "smooth_shade")


def skirt_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。

    周期数，以及决定周期数上限的基础段数和过渡带，用带“先限制周期数”的回调
    （_limit_then_rebuild）：在面板上调整这几项时，周期数始终停在有效范围内，
    每次加一都有作用，直到上限。
    """
    options = {} if update is None else {"update": update}
    limited = {} if update is None else {"update": _limit_then_rebuild}
    return {
        # --- 裙身 ---
        'waist_radius': FloatProperty(
            name="腰围半径", default=_D.waist_radius, min=0.01, soft_max=5.0, **options),
        'hem_radius': FloatProperty(
            name="裙摆半径", default=_D.hem_radius, min=0.01, soft_max=10.0, **options),
        'skirt_length': FloatProperty(
            name="裙长", default=_D.skirt_length, min=0.001, soft_max=10.0,
            description="不含腰头和褶边", **options),
        'waistband_height': FloatProperty(
            name="腰头高度", default=_D.waistband_height, min=0.0, soft_max=5.0,
            description="0 表示不做腰头", **options),
        'flare_power': FloatProperty(
            name="裙摆曲线", default=_D.flare_power, min=0.2, soft_max=4.0,
            description="1 = 直筒 A 字；越大下摆越向外张开", **options),
        'body_rows': IntProperty(
            name="裙身行数", default=_D.body_rows, min=1, soft_max=40, **options),
        'base_segments': IntProperty(
            name="基础段数", default=_D.base_segments, min=8, max=1024,
            description="裙身每圈顶点数；褶边从它的 2 倍起逐级翻倍，它也决定周期数的上限",
            **limited),

        # --- 褶边 ---
        'levels': IntProperty(
            name="细分级数", default=_D.levels, min=1, max=5,
            description="褶边顶点数逐级翻倍的次数", **options),
        'rows_per_level': IntProperty(
            name="每级行数", default=_D.rows_per_level, min=1, soft_max=16, **options),
        'ruffle_width': FloatProperty(
            name="褶边宽度", default=_D.ruffle_width, min=0.001, soft_max=5.0, **options),
        'seam_follow_body': BoolProperty(
            name="缝线处跟随裙身", default=_D.seam_follow_body,
            description="褶边在缝线处的外张角自动取裙身在裙摆处的张角，二者相切；取消后可手动填写",
            **options),
        'flare_seam': FloatProperty(
            name="缝线处外张角 (°)", default=_D.flare_seam, min=0.0, max=180.0,
            description="褶边在缝线处与竖直下垂方向的夹角，90 为水平向外；仅在取消“缝线处跟随裙身”后使用",
            **options),
        'flare_edge': FloatProperty(
            name="自由边外张角 (°)", default=_D.flare_edge, min=0.0, max=180.0,
            description="褶边在自由边处与竖直下垂方向的夹角", **options),
        'row_bias': FloatProperty(
            name="行距偏向缝线", default=_D.row_bias, min=0.2, soft_max=4.0,
            description="大于 1 时缝线一侧的行更密", **options),
        'transition': EnumProperty(
            name="过渡带",
            items=[
                (TRANSITION_TRI, "三角 + 四边", "每个粗环顶点下方一个三角和一个四边"),
                (TRANSITION_QUAD, "全四边", "全部为四边形；基础段数须为偶数"),
            ],
            default=_D.transition, **limited),

        # --- 波浪 ---
        'waves_big': IntProperty(
            name="大周期数", default=_D.waves_big, min=1,
            description="大波一圈的数量，任何整数都有效，最多到基础段数（所在循环边点数的一半）",
            **limited),
        'amp_big': FloatProperty(
            name="大波幅度", default=_D.amp_big, min=0.0, soft_max=1.0,
            description="大波在自由边处的幅度", **options),
        'phase_big': FloatProperty(
            name="大波相位 (°)", default=_D.phase_big, min=-360.0, max=360.0, **options),
        'big_power': FloatProperty(
            name="大波增长指数", default=_D.big_power, min=0.1, soft_max=4.0,
            description="幅度从缝线到自由边的增长曲线，越大越集中在自由边", **options),
        'waves_small': IntProperty(
            name="小周期数", default=_D.waves_small, min=0,
            description="细褶一圈的数量，0 表示不加；任何整数都有效，最多到基础段数的 2 倍。"
                        "小波只出现在第二次细分之后的环上", **limited),
        'amp_small': FloatProperty(
            name="小波幅度", default=_D.amp_small, min=0.0, soft_max=1.0,
            description="小波在自由边处的幅度；方向与大波垂直，在褶边面内沿坡向", **options),
        'phase_small': FloatProperty(
            name="小波相位 (°)", default=_D.phase_small, min=-360.0, max=360.0, **options),
        'jitter': FloatProperty(
            name="随机起伏", default=_D.jitter, min=0.0, max=1.0,
            description="每个波的幅度随机加减的比例，0 为严格周期", **options),
        'seed': IntProperty(
            name="随机种子", default=_D.seed, **options),

        # --- 层数 ---
        'tiers': IntProperty(
            name="褶边层数", default=_D.tiers, min=1, max=2, **options),
        'tier2_scale': FloatProperty(
            name="第二层宽度倍数", default=_D.tier2_scale, min=0.1, soft_max=4.0, **options),
        'tier2_phase': FloatProperty(
            name="第二层相位偏移 (°)", default=_D.tier2_phase, min=-360.0, max=360.0, **options),

        # --- 其他 ---
        'smooth_shade': BoolProperty(
            name="平滑着色", default=True,
            description="按面启用平滑着色", **options),
        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


def _build(p):
    verts, faces, _info = ruffle_math.build_skirt(p)
    return verts, faces


def regenerate(obj):
    """按物体上存的参数原地重建网格。"""
    return live.rebuild(obj, SETTINGS, RuffleParams, _build, ruffle_math.count_vertices)


def _changed(self, context):
    regenerate(self.id_data)


def _limit_then_rebuild(self, context):
    """周期数，或决定周期数上限的基础段数 / 过渡带变了：先把周期数限制到有效范围内，再重建。"""
    with live.suspended():       # 限制周期数时触发的嵌套回调不再各自重建，最后只重建一次
        ruffle_math.clamp_waves(self)
    regenerate(self.id_data)


class SkirtSettings(PropertyGroup):
    """存在物体上的裙子参数。"""

    __annotations__ = {**skirt_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_ruffle_skirt(Operator):
    """参数化生成带褶边（荷叶边）的裙子网格，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_ruffle_skirt"
    bl_label = "褶边裙子"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = skirt_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("RuffleSkirt")
        obj = bpy.data.objects.new("RuffleSkirt", mesh)
        context.collection.objects.link(obj)

        # 参数先存到物体上，再按存下来的参数重建：F9 面板与 N 面板走的是同一条路
        settings = live.attach(obj, SETTINGS, self)
        with live.suspended():
            limited = ruffle_math.clamp_waves(settings)     # 周期数超过上限的按上限计
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "褶边裙子没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location

        # 选中并激活：N 面板随即显示它的参数
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        if limited:
            self.report({'WARNING'}, "周期数超过了上限，已按上限计（上限是所在循环边点数的一半）")

        info = _info_of(obj)
        if not info['waves_small']:
            small = "无"
        elif info['small_on']:
            small = str(info['waves_small'])
        else:
            small = "{}（需要细分级数 ≥ 2）".format(info['waves_small'])
        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "褶边裙子：{} 顶点 / {} 面，大周期 {}，小周期 {}，缝线处 {:.1f}°，耗时 {:.0f} ms".format(
            len(mesh.vertices), len(mesh.polygons), info['waves_big'], small,
            info['seam_angle'], ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        # 预设按钮：直接以预设参数调用本算子（与海螺生成器的做法一致），点击即新建一条裙子。
        row = layout.row(align=True)
        for key, meta in skirt_presets.PRESETS.items():
            op = row.operator("meshgen.add_ruffle_skirt", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def _info_of(obj):
    """周期数吸附后的结果和缝线处的张角，只用于算子的状态栏提示。"""
    params = RuffleParams()
    settings = getattr(obj, SETTINGS)
    for name in RuffleParams.__slots__:
        setattr(params, name, getattr(settings, name))
    return ruffle_math.wave_info(params)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in skirt_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, skirt_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
        # 预设里的周期数可能超过当前基础段数允许的上限
        ruffle_math.clamp_waves(settings)
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="裙身", icon='MESH_CIRCLE')
    layout.prop(s, "waist_radius")
    layout.prop(s, "hem_radius")
    layout.prop(s, "skirt_length")
    layout.prop(s, "waistband_height")
    layout.prop(s, "flare_power")
    row = layout.row(align=True)
    row.prop(s, "body_rows")
    row.prop(s, "base_segments")

    layout.separator()
    layout.label(text="褶边", icon='MOD_SIMPLEDEFORM')
    layout.prop(s, "ruffle_width")
    layout.prop(s, "seam_follow_body")
    row = layout.row(align=True)
    if s.seam_follow_body:
        # 自动继承裙身时手动值不起作用：仍然显示，但灰掉
        manual = row.row(align=True)
        manual.enabled = False
        manual.prop(s, "flare_seam")
    else:
        row.prop(s, "flare_seam")
    row.prop(s, "flare_edge")
    row = layout.row(align=True)
    row.prop(s, "levels")
    row.prop(s, "rows_per_level")
    layout.prop(s, "row_bias")
    layout.prop(s, "transition")

    layout.separator()
    layout.label(text="波浪", icon='RNDCURVE')
    row = layout.row(align=True)
    row.prop(s, "waves_big")
    row.prop(s, "amp_big")
    layout.prop(s, "big_power")
    layout.prop(s, "phase_big")
    row = layout.row(align=True)
    row.prop(s, "waves_small")
    row.prop(s, "amp_small")
    if s.waves_small > 0:
        layout.prop(s, "phase_small")
        if s.levels < 2:
            layout.label(text="小波只出现在第二次细分之后，请把细分级数调到 2 以上", icon='INFO')
    big_max, small_max = ruffle_math.wave_limits(s.base_segments, s.transition)
    layout.label(text="上限：大周期 {}，小周期 {}（所在循环边点数的一半）".format(big_max, small_max),
                 icon='INFO')
    row = layout.row(align=True)
    row.prop(s, "jitter")
    if s.jitter > 0.0:
        row.prop(s, "seed")

    layout.separator()
    layout.label(text="层数", icon='LAYER_ACTIVE')
    layout.prop(s, "tiers")
    if s.tiers >= 2:
        layout.prop(s, "tier2_scale")
        layout.prop(s, "tier2_phase")

    layout.separator()
    layout.prop(s, "smooth_shade")
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(SkirtSettings)
    bpy.types.Object.meshgen_skirt = PointerProperty(type=SkirtSettings)
    bpy.utils.register_class(MESHGEN_OT_add_ruffle_skirt)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_ruffle_skirt)
    del bpy.types.Object.meshgen_skirt
    bpy.utils.unregister_class(SkirtSettings)
