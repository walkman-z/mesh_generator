"""纽扣生成器：圆片 + 边缘圆角 + 正面凹陷 + 二孔 / 四孔。

- 算子 meshgen.add_button：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 ButtonSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 button_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, PropertyGroup

from . import live, button_math, button_presets
from .button_math import ButtonParams

SETTINGS = "meshgen_button"     # 参数组在物体上的属性名
KIND = 'BUTTON'

_D = ButtonParams()

PRESET_KEEP = ("scale",)


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, ButtonParams, button_math.build_button,
                 button_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, ButtonParams, button_math.build_button,
                        button_math.count_vertices)


def button_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        'radius': FloatProperty(
            name="半径", default=_D.radius, min=0.01, soft_max=2.0, **options),
        'thickness': FloatProperty(
            name="厚度", default=_D.thickness, min=0.002, soft_max=0.5, **options),
        'edge_round': FloatProperty(
            name="边缘圆角", default=_D.edge_round, min=0.0, max=1.0,
            description="0 = 直角边缘，1 = 圆弧收边", **options),
        'dish_depth': FloatProperty(
            name="正面凹陷", default=_D.dish_depth, min=0.0, max=0.95,
            description="正面中心凹下去的深度（占半厚比例）", **options),
        'rim_width': FloatProperty(
            name="边缘平台", default=_D.rim_width, min=0.02, max=0.8,
            description="最外一圈平台占半径的比例", **options),
        'holes': EnumProperty(
            name="孔",
            items=[('FOUR', "四孔", "最常见的四眼纽扣"),
                   ('TWO', "两孔", "两眼纽扣"),
                   ('NONE', "无孔", "只有凹陷、没有孔")],
            default=_D.holes, **options),
        'hole_radius': FloatProperty(
            name="孔半径", default=_D.hole_radius, min=0.001, soft_max=0.2, **options),
        'hole_spacing': FloatProperty(
            name="孔距", default=_D.hole_spacing, min=0.0, max=0.78,
            description="孔心到圆心的距离占半径的比例", **options),
        'hole_chamfer': FloatProperty(
            name="孔口倒角", default=_D.hole_chamfer, min=0.0, max=0.7, **options),
        'segments': IntProperty(
            name="周向段数", default=_D.segments, min=8, soft_max=192, **options),
        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


class ButtonSettings(PropertyGroup):
    """存在物体上的纽扣参数。"""

    __annotations__ = {**button_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_button(Operator):
    """参数化生成纽扣，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_button"
    bl_label = "纽扣"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = button_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("Button")
        obj = bpy.data.objects.new("纽扣", mesh)
        context.collection.objects.link(obj)

        settings = live.attach(obj, SETTINGS, self)
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "纽扣没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "纽扣：{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for key, meta in button_presets.PRESETS.items():
            op = row.operator("meshgen.add_button", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in button_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, button_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="纽扣", icon='MESH_CIRCLE')
    row = layout.row(align=True)
    row.prop(s, "radius")
    row.prop(s, "thickness")
    row = layout.row(align=True)
    row.prop(s, "edge_round")
    row.prop(s, "dish_depth")
    layout.prop(s, "rim_width")

    layout.separator()
    layout.label(text="孔", icon='MESH_UVSPHERE')
    layout.prop(s, "holes")
    if s.holes != 'NONE':
        row = layout.row(align=True)
        row.prop(s, "hole_radius")
        row.prop(s, "hole_spacing")
        layout.prop(s, "hole_chamfer")

    layout.separator()
    layout.prop(s, "segments")
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(ButtonSettings)
    bpy.types.Object.meshgen_button = PointerProperty(type=ButtonSettings)
    bpy.utils.register_class(MESHGEN_OT_add_button)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_button)
    del bpy.types.Object.meshgen_button
    bpy.utils.unregister_class(ButtonSettings)
