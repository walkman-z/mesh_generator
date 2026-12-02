"""螺母生成器：六角外形 + 中心圆孔 + 上下倒角。

- 算子 meshgen.add_nut：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 NutSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 nut_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, PropertyGroup

from . import live, nut_math, nut_presets
from .nut_math import NutParams

SETTINGS = "meshgen_nut"     # 参数组在物体上的属性名
KIND = 'NUT'

_D = NutParams()

PRESET_KEEP = ("scale",)


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, NutParams, nut_math.build_nut,
                 nut_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, NutParams, nut_math.build_nut,
                        nut_math.count_vertices)


def nut_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        'across_flats': FloatProperty(
            name="对边距离", default=_D.across_flats, min=0.01, soft_max=2.0,
            description="六角形两条平行边的距离", **options),
        'thickness': FloatProperty(
            name="厚度", default=_D.thickness, min=0.005, soft_max=1.0, **options),
        'bore_radius': FloatProperty(
            name="中心孔半径", default=_D.bore_radius, min=0.001, soft_max=1.0, **options),
        'chamfer': FloatProperty(
            name="外倒角", default=_D.chamfer, min=0.0, max=0.45,
            description="六角柱体上下边缘的倒角", **options),
        'bore_chamfer': FloatProperty(
            name="孔口倒角", default=_D.bore_chamfer, min=0.0, max=0.45,
            description="中心孔两端的倒角，和真实螺母一样", **options),
        'segments': IntProperty(
            name="圆孔段数", default=_D.segments, min=6, soft_max=96, **options),
        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


class NutSettings(PropertyGroup):
    """存在物体上的螺母参数。"""

    __annotations__ = {**nut_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_nut(Operator):
    """参数化生成螺母，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_nut"
    bl_label = "螺母"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = nut_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("Nut")
        obj = bpy.data.objects.new("螺母", mesh)
        context.collection.objects.link(obj)

        settings = live.attach(obj, SETTINGS, self)
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "螺母没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "螺母：{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for key, meta in nut_presets.PRESETS.items():
            op = row.operator("meshgen.add_nut", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in nut_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, nut_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="外形", icon='MESH_CYLINDER')
    row = layout.row(align=True)
    row.prop(s, "across_flats")
    row.prop(s, "thickness")
    layout.prop(s, "chamfer")

    layout.separator()
    layout.label(text="中心孔", icon='MESH_CIRCLE')
    row = layout.row(align=True)
    row.prop(s, "bore_radius")
    row.prop(s, "bore_chamfer")
    layout.prop(s, "segments")

    layout.separator()
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(NutSettings)
    bpy.types.Object.meshgen_nut = PointerProperty(type=NutSettings)
    bpy.utils.register_class(MESHGEN_OT_add_nut)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_nut)
    del bpy.types.Object.meshgen_nut
    bpy.utils.unregister_class(NutSettings)
