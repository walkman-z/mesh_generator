"""齿轮生成器：渐开线齿廓的齿盘 + 中心孔 + 可选轮毂。

- 算子 meshgen.add_gear：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 GearSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 gear_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, PropertyGroup

from . import live, gear_math, gear_presets
from .gear_math import GearParams

SETTINGS = "meshgen_gear"     # 参数组在物体上的属性名
KIND = 'GEAR'

_D = GearParams()

PRESET_KEEP = ("scale",)


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, GearParams, gear_math.build_gear,
                 gear_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, GearParams, gear_math.build_gear,
                        gear_math.count_vertices)


def gear_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        'teeth': IntProperty(
            name="齿数", default=_D.teeth, min=3, max=200,
            description="齿的数量；越多越像细齿齿轮", **options),
        'module': FloatProperty(
            name="模数", default=_D.module, min=0.005, soft_max=0.5,
            description="分度圆直径 = 模数 × 齿数，决定齿的大小", **options),
        'pressure_angle': FloatProperty(
            name="压力角 (°)", default=_D.pressure_angle, min=5.0, max=45.0,
            description="齿侧与半径的夹角，标准齿轮是 20°", **options),
        'thickness': FloatProperty(
            name="厚度", default=_D.thickness, min=0.001, soft_max=1.0, **options),
        'bore_radius': FloatProperty(
            name="中心孔半径", default=_D.bore_radius, min=0.0, soft_max=1.0,
            description="0 = 实心齿轮", **options),
        'tip_chamfer': FloatProperty(
            name="齿顶收窄", default=_D.tip_chamfer, min=0.0, max=0.9,
            description="齿顶平台相对齿宽的收窄比例；0 = 齿顶最宽", **options),
        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


class GearSettings(PropertyGroup):
    """存在物体上的齿轮参数。"""

    __annotations__ = {**gear_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_gear(Operator):
    """参数化生成齿轮，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_gear"
    bl_label = "齿轮"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = gear_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("Gear")
        obj = bpy.data.objects.new("齿轮", mesh)
        context.collection.objects.link(obj)

        settings = live.attach(obj, SETTINGS, self)
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "齿轮没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "齿轮：{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for key, meta in gear_presets.PRESETS.items():
            op = row.operator("meshgen.add_gear", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in gear_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, gear_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="齿盘", icon='MESH_CIRCLE')
    row = layout.row(align=True)
    row.prop(s, "teeth")
    row.prop(s, "module")
    layout.prop(s, "pressure_angle")
    row = layout.row(align=True)
    row.prop(s, "thickness")
    row.prop(s, "tip_chamfer")

    layout.separator()
    layout.label(text="中心", icon='MESH_CYLINDER')
    layout.prop(s, "bore_radius")

    layout.separator()
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(GearSettings)
    bpy.types.Object.meshgen_gear = PointerProperty(type=GearSettings)
    bpy.utils.register_class(MESHGEN_OT_add_gear)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_gear)
    del bpy.types.Object.meshgen_gear
    bpy.utils.unregister_class(GearSettings)
