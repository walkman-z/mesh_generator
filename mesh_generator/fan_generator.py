"""折扇生成器：折裥扇面 + 扇骨。

- 算子 meshgen.add_fan：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 FanSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 fan_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, PropertyGroup

from . import fan_math, fan_presets, live
from .fan_math import FanParams

SETTINGS = "meshgen_fan"     # 参数组在物体上的属性名
KIND = 'FAN'

_D = FanParams()

PRESET_KEEP = ("scale",)


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, FanParams, fan_math.build_fan,
                 fan_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, FanParams, fan_math.build_fan,
                        fan_math.count_vertices)


def fan_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        # --- 扇面 ---
        'outer_radius': FloatProperty(
            name="扇面半径", default=_D.outer_radius, min=0.05, soft_max=5.0, **options),
        'inner_radius': FloatProperty(
            name="内缘半径", default=_D.inner_radius, min=0.0, soft_max=2.0,
            description="轴心到扇面起点的距离；0 表示扇面一直收到轴心", **options),
        'angle': FloatProperty(
            name="展开角度 (°)", default=_D.angle, min=10.0, max=360.0,
            description="扇面张开的度数；180 是完全展开的半圆，360 是整圆", **options),
        'start_angle': FloatProperty(
            name="起始方向 (°)", default=_D.start_angle, min=-360.0, max=360.0,
            description="扇面起始边指向的方向", **options),
        'ribs': IntProperty(
            name="扇骨数", default=_D.ribs, min=2, max=128,
            description="扇骨数量，也就是折裥数；只能是偶数（会自动取偶）", **options),
        'pleat_depth': FloatProperty(
            name="折裥深度", default=_D.pleat_depth, min=0.0, soft_max=0.5,
            description="相邻折片在外缘上错开的距离，形成锯齿；0 是平扇面", **options),
        'thickness': FloatProperty(
            name="扇面厚度", default=_D.thickness, min=0.001, soft_max=0.2, **options),
        'edge_curve': FloatProperty(
            name="外缘弧度", default=_D.edge_curve, min=0.0, max=1.0,
            description="0 = 外缘是直边（弦），1 = 完整圆弧", **options),

        # --- 扇骨 ---
        'rib_width': FloatProperty(
            name="扇骨宽度", default=_D.rib_width, min=0.001, soft_max=0.2, **options),
        'rib_thickness': FloatProperty(
            name="扇骨厚度", default=_D.rib_thickness, min=0.001, soft_max=0.2, **options),
        'rib_extension': FloatProperty(
            name="扇骨外伸", default=_D.rib_extension, min=0.0, soft_max=0.5,
            description="扇骨超出扇面外缘的长度", **options),

        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


class FanSettings(PropertyGroup):
    """存在物体上的折扇参数。"""

    __annotations__ = {**fan_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_fan(Operator):
    """参数化生成折扇，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_fan"
    bl_label = "折扇"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = fan_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("Fan")
        obj = bpy.data.objects.new("Fan", mesh)
        context.collection.objects.link(obj)

        settings = live.attach(obj, SETTINGS, self)
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "折扇没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "折扇：{} 根扇骨，{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            settings.ribs, len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for key, meta in fan_presets.PRESETS.items():
            op = row.operator("meshgen.add_fan", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in fan_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, fan_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="扇面", icon='MESH_CIRCLE')
    row = layout.row(align=True)
    row.prop(s, "outer_radius")
    row.prop(s, "inner_radius")
    layout.prop(s, "angle")
    layout.prop(s, "start_angle")

    layout.separator()
    layout.label(text="折裥", icon='MOD_SIMPLEDEFORM')
    row = layout.row(align=True)
    row.prop(s, "ribs")
    row.prop(s, "pleat_depth")
    row = layout.row(align=True)
    row.prop(s, "thickness")
    row.prop(s, "edge_curve")

    layout.separator()
    layout.label(text="扇骨", icon='EDGESEL')
    row = layout.row(align=True)
    row.prop(s, "rib_width")
    row.prop(s, "rib_thickness")
    layout.prop(s, "rib_extension")

    layout.separator()
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(FanSettings)
    bpy.types.Object.meshgen_fan = PointerProperty(type=FanSettings)
    bpy.utils.register_class(MESHGEN_OT_add_fan)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_fan)
    del bpy.types.Object.meshgen_fan
    bpy.utils.unregister_class(FanSettings)
