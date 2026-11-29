"""蝴蝶结生成器：二次元装饰蝴蝶结（扁平双环 + 中心结 + 短飘带）。

- 算子 meshgen.add_bow：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 BowSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 bow_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, PropertyGroup

from . import bow_math, bow_presets, live
from .bow_math import BowParams

SETTINGS = "meshgen_bow"     # 参数组在物体上的属性名
KIND = 'BOW'

_D = BowParams()

# 套用预设时保持当前值的参数：只有显示与缩放，形状参数全部由预设决定。
PRESET_KEEP = ("scale",)


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, BowParams, bow_math.build_bow,
                 bow_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, BowParams, bow_math.build_bow,
                        bow_math.count_vertices)


def bow_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        # --- 环 ---
        'loop_length': FloatProperty(
            name="环长度", default=_D.loop_length, min=0.01, soft_max=3.0,
            description="环从中心向两侧伸出的长度", **options),
        'loop_width': FloatProperty(
            name="环宽度", default=_D.loop_width, min=0.01, soft_max=3.0,
            description="环在前后方向的半宽；越大环越胖", **options),
        'loop_spread': FloatProperty(
            name="环外张角 (°)", default=_D.loop_spread, min=-45.0, max=60.0,
            description="环面绕竖轴向外旋开的角度，做出两翼张开的样子", **options),
        'loop_round': FloatProperty(
            name="瓣饱满度", default=_D.loop_round, min=0.15, max=1.0,
            description="环外缘的圆润程度：越大越像饱满的心形瓣，越小越细长", **options),
        'loop_neck': FloatProperty(
            name="根部收窄", default=_D.loop_neck, min=0.0, max=0.9,
            description="环在中心结处收窄多少；0 为完全不收", **options),
        'loop_lift': FloatProperty(
            name="环末端抬起", default=_D.loop_lift, min=-0.5, soft_max=0.8,
            description="环最外端离中心的高度；负值让环下垂", **options),
        'loop_curl': FloatProperty(
            name="环面弧度", default=_D.loop_curl, min=0.0, soft_max=1.0,
            description="环面外缘向下卷的弧度；0 为完全平坦", **options),
        'loop_stand': FloatProperty(
            name="两翼上翘 (°)", default=_D.loop_stand, min=-60.0, max=80.0,
            description="环面绕横轴立起的角度：越大两翼越向上翘，这是二次元蝴蝶结"
                        "最典型的特征", **options),
        'petal_top': FloatProperty(
            name="瓣上缘压扁", default=_D.petal_top, min=0.3, max=1.5,
            description="瓣上侧相对下侧的宽度比：小于 1 时上缘更平、下缘更圆，"
                        "两个瓣合起来才像蝴蝶翅膀而不是两个圆盘", **options),

        # --- 布面 ---
        'thickness': FloatProperty(
            name="布面厚度", default=_D.thickness, min=0.001, soft_max=0.3, **options),
        'crown': FloatProperty(
            name="中间鼓起", default=_D.crown, min=0.0, max=3.0,
            description="环面中间比边缘厚多少；0 为等厚的平板", **options),

        # --- 飘带 ---
        'tail_length': FloatProperty(
            name="飘带长度", default=_D.tail_length, min=0.0, soft_max=3.0,
            description="0 表示不做飘带", **options),
        'tail_width': FloatProperty(
            name="飘带宽度", default=_D.tail_width, min=0.005, soft_max=1.0, **options),
        'tail_spread': FloatProperty(
            name="飘带分开角 (°)", default=_D.tail_spread, min=-45.0, max=60.0,
            description="两条飘带向外分开的角度", **options),
        'tail_notch': FloatProperty(
            name="燕尾剪口", default=_D.tail_notch, min=0.0, max=1.0,
            description="飘带末端的 V 形剪口深度；0 为平口", **options),
        'tail_curl': FloatProperty(
            name="飘带卷起", default=_D.tail_curl, min=-0.5, soft_max=0.5,
            description="飘带向前卷起的量", **options),

        # --- 中心结 ---
        'knot_width': FloatProperty(
            name="中心结宽", default=_D.knot_width, min=0.001, soft_max=1.0, **options),
        'knot_height': FloatProperty(
            name="中心结高", default=_D.knot_height, min=0.001, soft_max=1.0, **options),
        'knot_depth': FloatProperty(
            name="中心结厚", default=_D.knot_depth, min=0.001, soft_max=1.0, **options),

        # --- 细分 ---
        'segments': IntProperty(
            name="环周向段数", default=_D.segments, min=6, soft_max=96,
            description="环轮廓一圈的段数；越大外缘越圆", **options),
        'rings': IntProperty(
            name="环径向圈数", default=_D.rings, min=1, max=16,
            description="环从根部到边缘的圈数；越大曲面越细腻", **options),

        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


class BowSettings(PropertyGroup):
    """存在物体上的蝴蝶结参数。"""

    __annotations__ = {**bow_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_bow(Operator):
    """参数化生成装饰蝴蝶结，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_bow"
    bl_label = "蝴蝶结"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = bow_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("Bow")
        obj = bpy.data.objects.new("Bow", mesh)
        context.collection.objects.link(obj)

        settings = live.attach(obj, SETTINGS, self)
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "蝴蝶结没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "蝴蝶结：{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for key, meta in bow_presets.PRESETS.items():
            op = row.operator("meshgen.add_bow", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in bow_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, bow_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="环", icon='MESH_CIRCLE')
    row = layout.row(align=True)
    row.prop(s, "loop_length")
    row.prop(s, "loop_width")
    row = layout.row(align=True)
    row.prop(s, "loop_spread")
    row.prop(s, "loop_round")
    row = layout.row(align=True)
    row.prop(s, "loop_neck")
    row.prop(s, "loop_lift")
    layout.prop(s, "loop_curl")
    row = layout.row(align=True)
    row.prop(s, "loop_stand")
    row.prop(s, "petal_top")

    layout.separator()
    layout.label(text="布面", icon='MOD_SOLIDIFY')
    row = layout.row(align=True)
    row.prop(s, "thickness")
    row.prop(s, "crown")

    layout.separator()
    layout.label(text="飘带", icon='MOD_SIMPLEDEFORM')
    layout.prop(s, "tail_length")
    if s.tail_length > 0.0:
        row = layout.row(align=True)
        row.prop(s, "tail_width")
        row.prop(s, "tail_spread")
        row = layout.row(align=True)
        row.prop(s, "tail_notch")
        row.prop(s, "tail_curl")

    layout.separator()
    layout.label(text="中心结", icon='MESH_CUBE')
    row = layout.row(align=True)
    row.prop(s, "knot_width")
    row.prop(s, "knot_height")
    layout.prop(s, "knot_depth")

    layout.separator()
    row = layout.row(align=True)
    row.prop(s, "segments")
    row.prop(s, "rings")
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(BowSettings)
    bpy.types.Object.meshgen_bow = PointerProperty(type=BowSettings)
    bpy.utils.register_class(MESHGEN_OT_add_bow)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_bow)
    del bpy.types.Object.meshgen_bow
    bpy.utils.unregister_class(BowSettings)
