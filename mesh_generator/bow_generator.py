"""蝴蝶结生成器。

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


def bow_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        # --- 环 ---
        'loop_length': FloatProperty(
            name="环长度", default=_D.loop_length, min=0.01, soft_max=5.0,
            description="环从中心结伸出去的远近", **options),
        'loop_width': FloatProperty(
            name="环张角", default=_D.loop_width, min=0.01, soft_max=3.0,
            description="环在前后方向的张开半宽；越大环越圆、越接近蝴蝶翅膀", **options),
        'loop_spread': FloatProperty(
            name="环外张角 (°)", default=_D.loop_spread, min=-60.0, max=80.0,
            description="环整体向外、向上翻起的角度", **options),
        'loop_lift': FloatProperty(
            name="环末端抬起", default=_D.loop_lift, min=-1.0, soft_max=1.0,
            description="环最外端离中心结的高度；负值让环下垂", **options),
        'loop_twist': FloatProperty(
            name="环面扭转 (°)", default=_D.loop_twist, min=-90.0, max=90.0,
            description="环截面绕路径的扭转，控制缎带面朝外的程度", **options),

        # --- 缎带 ---
        'ribbon_width': FloatProperty(
            name="缎带宽度", default=_D.ribbon_width, min=0.005, soft_max=1.0, **options),
        'ribbon_thickness': FloatProperty(
            name="缎带厚度", default=_D.ribbon_thickness, min=0.001, soft_max=0.5, **options),
        'ribbon_round': FloatProperty(
            name="缎带圆角", default=_D.ribbon_round, min=0.0, max=1.0,
            description="截面圆角比例：0 = 锋利矩形截面，1 = 接近椭圆", **options),

        # --- 垂带 ---
        'tail_length': FloatProperty(
            name="垂带长度", default=_D.tail_length, min=0.0, soft_max=5.0,
            description="0 表示不做垂带", **options),
        'tail_width': FloatProperty(
            name="垂带宽度", default=_D.tail_width, min=0.005, soft_max=1.0, **options),
        'tail_flare': FloatProperty(
            name="垂带下端倍数", default=_D.tail_flare, min=0.2, soft_max=4.0,
            description="垂带末端相对上端的宽度倍数", **options),
        'tail_swallow': FloatProperty(
            name="燕尾剪口", default=_D.tail_swallow, min=0.0, max=1.0,
            description="垂带末端的 V 形剪口深度；0 为平口", **options),
        'tail_curls': FloatProperty(
            name="垂带末端卷起 (°)", default=_D.tail_curls, min=-90.0, max=90.0,
            description="垂带末端向前卷起的角度", **options),

        # --- 中心结 ---
        'knot_width': FloatProperty(
            name="中心结宽", default=_D.knot_width, min=0.001, soft_max=1.0, **options),
        'knot_height': FloatProperty(
            name="中心结高", default=_D.knot_height, min=0.001, soft_max=1.0, **options),
        'knot_depth': FloatProperty(
            name="中心结厚", default=_D.knot_depth, min=0.001, soft_max=1.0, **options),

        # --- 细分 ---
        'segments': IntProperty(
            name="环/垂带段数", default=_D.segments, min=4, soft_max=64,
            description="沿环与垂带路径的段数", **options),
        'tail_segments': IntProperty(
            name="截面段数", default=_D.tail_segments, min=1, max=8,
            description="缎带截面每个圆角的细分；1 时截面是矩形", **options),

        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, BowParams, bow_math.build_bow,
                 bow_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, BowParams, bow_math.build_bow,
                        bow_math.count_vertices)


class BowSettings(PropertyGroup):
    """存在物体上的蝴蝶结参数。"""

    __annotations__ = {**bow_props(update=_changed), **live.internal_props()}

class MESHGEN_OT_add_bow(Operator):
    """参数化生成蝴蝶结，添加到 3D 游标处；之后可在 N 面板里实时调参"""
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
    layout.prop(s, "loop_spread")
    row = layout.row(align=True)
    row.prop(s, "loop_lift")
    row.prop(s, "loop_twist")

    layout.separator()
    layout.label(text="缎带", icon='EDGESEL')
    row = layout.row(align=True)
    row.prop(s, "ribbon_width")
    row.prop(s, "ribbon_thickness")
    layout.prop(s, "ribbon_round")

    layout.separator()
    layout.label(text="垂带", icon='MOD_SIMPLEDEFORM')
    layout.prop(s, "tail_length")
    if s.tail_length > 0.0:
        row = layout.row(align=True)
        row.prop(s, "tail_width")
        row.prop(s, "tail_flare")
        row = layout.row(align=True)
        row.prop(s, "tail_swallow")
        row.prop(s, "tail_curls")

    layout.separator()
    layout.label(text="中心结", icon='MESH_CUBE')
    row = layout.row(align=True)
    row.prop(s, "knot_width")
    row.prop(s, "knot_height")
    layout.prop(s, "knot_depth")

    layout.separator()
    row = layout.row(align=True)
    row.prop(s, "segments")
    row.prop(s, "tail_segments")
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(BowSettings)
    bpy.types.Object.meshgen_bow = PointerProperty(type=BowSettings)
    bpy.utils.register_class(MESHGEN_OT_add_bow)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_bow)
    del bpy.types.Object.meshgen_bow
    bpy.utils.unregister_class(BowSettings)
