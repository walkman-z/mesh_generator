"""雨伞生成器：伞面 + 伞尖 + 伞柄 + 骨架。

- 算子 meshgen.add_umbrella：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 UmbrellaSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 umbrella_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, PropertyGroup

from . import umbrella_math, umbrella_presets, live
from .umbrella_math import UmbrellaParams

SETTINGS = "meshgen_umbrella"     # 参数组在物体上的属性名
KIND = 'UMBRELLA'

_D = UmbrellaParams()

PRESET_KEEP = ("scale",)


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, UmbrellaParams, umbrella_math.build_umbrella,
                 umbrella_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, UmbrellaParams, umbrella_math.build_umbrella,
                        umbrella_math.count_vertices)


def umbrella_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        # --- 伞面 ---
        'canopy_radius': FloatProperty(
            name="伞面半径", default=_D.canopy_radius, min=0.05, soft_max=5.0, **options),
        'canopy_height': FloatProperty(
            name="伞面高度", default=_D.canopy_height, min=0.01, soft_max=3.0,
            description="伞顶到伞缘的垂直落差；越大伞面越拱", **options),
        'ribs': IntProperty(
            name="伞骨数", default=_D.ribs, min=3, max=64,
            description="伞面棱线数，也是伞缘波浪的周期数", **options),
        'scallop': FloatProperty(
            name="伞缘波浪", default=_D.scallop, min=0.0, max=1.0,
            description="伞缘的凹陷程度：0 = 圆形伞缘，1 = 深波浪", **options),
        'sag': FloatProperty(
            name="伞面下垂", default=_D.sag, min=0.0, max=1.0,
            description="伞骨之间的面料下垂量：0 = 完全绷平，越大越松垮", **options),
        'canopy_thickness': FloatProperty(
            name="伞面厚度", default=_D.canopy_thickness, min=0.001, soft_max=0.2,
            **options),

        # --- 伞柄 ---
        'shaft_radius': FloatProperty(
            name="伞柄半径", default=_D.shaft_radius, min=0.001, soft_max=0.2, **options),
        'shaft_length': FloatProperty(
            name="伞柄长度", default=_D.shaft_length, min=0.01, soft_max=5.0, **options),
        'hook': FloatProperty(
            name="弯钩半径", default=_D.hook, min=0.0, soft_max=0.5,
            description="伞柄末端弯钩的半径；0 = 直柄", **options),

        # --- 伞尖 ---
        'tip_length': FloatProperty(
            name="伞尖长度", default=_D.tip_length, min=0.0, soft_max=1.0, **options),
        'show_tip': BoolProperty(
            name="做伞尖", default=_D.show_tip, **options),

        # --- 骨架 ---
        'show_ribs': BoolProperty(
            name="做骨架", default=_D.show_ribs,
            description="沿伞面加一圈细条表示伞骨", **options),
        'rib_width': FloatProperty(
            name="骨架宽度", default=_D.rib_width, min=0.001, soft_max=0.1, **options),

        # --- 细分 ---
        'segments_per_rib': IntProperty(
            name="每骨细分", default=_D.segments_per_rib, min=1, max=16,
            description="每两根伞骨之间沿环向的细分数", **options),
        'rows': IntProperty(
            name="伞面行数", default=_D.rows, min=2, max=32,
            description="沿伞面母线（从伞顶到伞缘）的行数", **options),

        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


class UmbrellaSettings(PropertyGroup):
    """存在物体上的雨伞参数。"""

    __annotations__ = {**umbrella_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_umbrella(Operator):
    """参数化生成雨伞，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_umbrella"
    bl_label = "雨伞"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = umbrella_props()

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
            self.report({'ERROR'}, "雨伞没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "雨伞：{} 根伞骨，{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            settings.ribs, len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for key, meta in umbrella_presets.PRESETS.items():
            op = row.operator("meshgen.add_umbrella", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in umbrella_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, umbrella_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="伞面", icon='MESH_UVSPHERE')
    row = layout.row(align=True)
    row.prop(s, "canopy_radius")
    row.prop(s, "canopy_height")
    row = layout.row(align=True)
    row.prop(s, "ribs")
    row.prop(s, "sag")
    layout.prop(s, "scallop")
    layout.prop(s, "canopy_thickness")

    layout.separator()
    layout.label(text="伞尖", icon='TRIA_UP')
    layout.prop(s, "show_tip")
    if s.show_tip:
        layout.prop(s, "tip_length")

    layout.separator()
    layout.label(text="伞柄", icon='MESH_CYLINDER')
    row = layout.row(align=True)
    row.prop(s, "shaft_radius")
    row.prop(s, "shaft_length")
    layout.prop(s, "hook")

    layout.separator()
    layout.label(text="骨架", icon='EDGESEL')
    layout.prop(s, "show_ribs")
    if s.show_ribs:
        layout.prop(s, "rib_width")

    layout.separator()
    row = layout.row(align=True)
    row.prop(s, "rows")
    row.prop(s, "segments_per_rib")
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(UmbrellaSettings)
    bpy.types.Object.meshgen_umbrella = PointerProperty(type=UmbrellaSettings)
    bpy.utils.register_class(MESHGEN_OT_add_umbrella)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_umbrella)
    del bpy.types.Object.meshgen_umbrella
    bpy.utils.unregister_class(UmbrellaSettings)
