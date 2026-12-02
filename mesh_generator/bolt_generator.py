"""螺栓生成器：六角头 + 螺纹杆 + 末端倒角。

- 算子 meshgen.add_bolt：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 BoltSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 bolt_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, PropertyGroup

from . import live, bolt_math, bolt_presets
from .bolt_math import BoltParams

SETTINGS = "meshgen_bolt"     # 参数组在物体上的属性名
KIND = 'BOLT'

_D = BoltParams()

PRESET_KEEP = ("scale",)


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, BoltParams, bolt_math.build_bolt,
                 bolt_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, BoltParams, bolt_math.build_bolt,
                        bolt_math.count_vertices)


def bolt_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        'head_radius': FloatProperty(
            name="头外接半径", default=_D.head_radius, min=0.01, soft_max=2.0, **options),
        'head_height': FloatProperty(
            name="头高", default=_D.head_height, min=0.005, soft_max=1.0, **options),
        'head_chamfer': FloatProperty(
            name="头顶倒角", default=_D.head_chamfer, min=0.0, max=0.9, **options),
        'shaft_radius': FloatProperty(
            name="杆半径", default=_D.shaft_radius, min=0.005, soft_max=1.0, **options),
        'shaft_length': FloatProperty(
            name="杆长", default=_D.shaft_length, min=0.01, soft_max=5.0, **options),
        'thread_length': FloatProperty(
            name="螺纹段长", default=_D.thread_length, min=0.0, soft_max=5.0,
            description="从头部开始多长的一段带螺纹；0 = 光杆", **options),
        'thread_depth': FloatProperty(
            name="螺纹牙深", default=_D.thread_depth, min=0.0, soft_max=0.2, **options),
        'pitch': FloatProperty(
            name="螺距", default=_D.pitch, min=0.005, soft_max=1.0,
            description="相邻两圈螺纹的间距", **options),
        'tip_chamfer': FloatProperty(
            name="末端倒角", default=_D.tip_chamfer, min=0.0, soft_max=0.5, **options),
        'segments': IntProperty(
            name="周向段数", default=_D.segments, min=6, soft_max=96, **options),
        'shaft_rows': IntProperty(
            name="杆细分行数", default=_D.shaft_rows, min=3, soft_max=200,
            description="越高螺纹越平滑，顶点也越多", **options),
        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


class BoltSettings(PropertyGroup):
    """存在物体上的螺栓参数。"""

    __annotations__ = {**bolt_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_bolt(Operator):
    """参数化生成螺栓，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_bolt"
    bl_label = "螺栓"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = bolt_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("Bolt")
        obj = bpy.data.objects.new("螺栓", mesh)
        context.collection.objects.link(obj)

        settings = live.attach(obj, SETTINGS, self)
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "螺栓没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "螺栓：{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for key, meta in bolt_presets.PRESETS.items():
            op = row.operator("meshgen.add_bolt", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in bolt_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, bolt_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="头部", icon='MESH_CYLINDER')
    row = layout.row(align=True)
    row.prop(s, "head_radius")
    row.prop(s, "head_height")
    layout.prop(s, "head_chamfer")

    layout.separator()
    layout.label(text="杆与螺纹", icon='MOD_SCREW')
    row = layout.row(align=True)
    row.prop(s, "shaft_radius")
    row.prop(s, "shaft_length")
    row = layout.row(align=True)
    row.prop(s, "thread_length")
    row.prop(s, "thread_depth")
    row = layout.row(align=True)
    row.prop(s, "pitch")
    row.prop(s, "tip_chamfer")

    layout.separator()
    layout.label(text="细分", icon='MOD_SUBSURF')
    row = layout.row(align=True)
    row.prop(s, "segments")
    row.prop(s, "shaft_rows")

    layout.separator()
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(BoltSettings)
    bpy.types.Object.meshgen_bolt = PointerProperty(type=BoltSettings)
    bpy.utils.register_class(MESHGEN_OT_add_bolt)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_bolt)
    del bpy.types.Object.meshgen_bolt
    bpy.utils.unregister_class(BoltSettings)
