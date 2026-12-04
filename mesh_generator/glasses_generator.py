"""眼镜生成器：两个镜框 + 鼻梁 + 两条镜腿。

- 算子 meshgen.add_glasses：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 GlassesSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 glasses_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, PropertyGroup

from . import live, glasses_math, glasses_presets
from .glasses_math import GlassesParams

SETTINGS = "meshgen_glasses"     # 参数组在物体上的属性名
KIND = 'GLASSES'

_D = GlassesParams()

PRESET_KEEP = ("scale",)


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, GlassesParams, glasses_math.build_glasses,
                 glasses_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, GlassesParams, glasses_math.build_glasses,
                        glasses_math.count_vertices)


def glasses_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        'lens_shape': EnumProperty(
            name="镜片形状",
            items=[('ROUND', "圆形", "经典的圆框眼镜"),
                   ('OVAL', "椭圆", "横向拉长的椭圆"),
                   ('SQUARE', "圆角方", "偏方形的镜框")],
            default=_D.lens_shape, **options),
        'lens_radius': FloatProperty(
            name="镜片半径", default=_D.lens_radius, min=0.02, soft_max=1.0, **options),
        'lens_width': FloatProperty(
            name="横向拉伸", default=_D.lens_width, min=0.2, soft_max=3.0, **options),
        'lens_height': FloatProperty(
            name="纵向拉伸", default=_D.lens_height, min=0.2, soft_max=3.0, **options),
        'bridge_gap': FloatProperty(
            name="镜片间距", default=_D.bridge_gap, min=0.0, soft_max=0.6,
            description="两个镜片之间的水平间隙", **options),

        'rim_width': FloatProperty(
            name="镜框宽度", default=_D.rim_width, min=0.001, soft_max=0.2,
            description="镜框的径向宽度", **options),
        'rim_thickness': FloatProperty(
            name="镜框厚度", default=_D.rim_thickness, min=0.001, soft_max=0.2,
            description="镜框沿视线方向的厚度", **options),

        'with_lenses': BoolProperty(
            name="填充镜片", default=_D.with_lenses,
            description="在镜框内生成一层薄镜片", **options),
        'lens_thickness': FloatProperty(
            name="镜片厚度", default=_D.lens_thickness, min=0.0005, soft_max=0.1, **options),

        'bridge_width': FloatProperty(
            name="鼻梁宽度", default=_D.bridge_width, min=0.001, soft_max=0.2, **options),
        'bridge_lift': FloatProperty(
            name="鼻梁抬高", default=_D.bridge_lift, min=-0.5, soft_max=0.5,
            description="鼻梁相对镜框中心的垂直偏移；正数上抬", **options),

        'temple_length': FloatProperty(
            name="镜腿长度", default=_D.temple_length, min=0.0, soft_max=4.0, **options),
        'temple_drop': FloatProperty(
            name="镜腿下垂", default=_D.temple_drop, min=-1.0, soft_max=1.5,
            description="镜腿末端向下弯折的量", **options),
        'temple_thickness': FloatProperty(
            name="镜腿粗细", default=_D.temple_thickness, min=0.001, soft_max=0.15, **options),

        'rim_segments': IntProperty(
            name="镜框段数", default=_D.rim_segments, min=12, soft_max=192,
            description="镜框一圈的分段数；越高越圆滑", **options),
        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


class GlassesSettings(PropertyGroup):
    """存在物体上的眼镜参数。"""

    __annotations__ = {**glasses_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_glasses(Operator):
    """参数化生成眼镜，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_glasses"
    bl_label = "眼镜"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = glasses_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("Glasses")
        obj = bpy.data.objects.new("眼镜", mesh)
        context.collection.objects.link(obj)

        settings = live.attach(obj, SETTINGS, self)
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "眼镜没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "眼镜：{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for key, meta in glasses_presets.PRESETS.items():
            op = row.operator("meshgen.add_glasses", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in glasses_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, glasses_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="镜框", icon='MESH_CIRCLE')
    layout.prop(s, "lens_shape")
    row = layout.row(align=True)
    row.prop(s, "lens_radius")
    row.prop(s, "bridge_gap")
    row = layout.row(align=True)
    row.prop(s, "lens_width")
    row.prop(s, "lens_height")
    row = layout.row(align=True)
    row.prop(s, "rim_width")
    row.prop(s, "rim_thickness")

    layout.separator()
    layout.label(text="镜片", icon='MESH_PLANE')
    layout.prop(s, "with_lenses")
    if s.with_lenses:
        layout.prop(s, "lens_thickness")

    layout.separator()
    layout.label(text="鼻梁", icon='AUTOMERGE_ON')
    row = layout.row(align=True)
    row.prop(s, "bridge_width")
    row.prop(s, "bridge_lift")

    layout.separator()
    layout.label(text="镜腿", icon='EDGESEL')
    row = layout.row(align=True)
    row.prop(s, "temple_length")
    row.prop(s, "temple_drop")
    layout.prop(s, "temple_thickness")

    layout.separator()
    layout.prop(s, "rim_segments")
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(GlassesSettings)
    bpy.types.Object.meshgen_glasses = PointerProperty(type=GlassesSettings)
    bpy.utils.register_class(MESHGEN_OT_add_glasses)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_glasses)
    del bpy.types.Object.meshgen_glasses
    bpy.utils.unregister_class(GlassesSettings)
