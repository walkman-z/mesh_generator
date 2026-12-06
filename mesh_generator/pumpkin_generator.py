"""南瓜生成器：瓣状球体 + 顶部凹陷 + 瓜蒂。

- 算子 meshgen.add_pumpkin：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 PumpkinSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 pumpkin_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, PropertyGroup

from . import live, pumpkin_math, pumpkin_presets
from .pumpkin_math import PumpkinParams

SETTINGS = "meshgen_pumpkin"     # 参数组在物体上的属性名
KIND = 'PUMPKIN'

_D = PumpkinParams()

PRESET_KEEP = ("scale",)


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, PumpkinParams, pumpkin_math.build_pumpkin,
                 pumpkin_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, PumpkinParams, pumpkin_math.build_pumpkin,
                        pumpkin_math.count_vertices)


def pumpkin_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        'radius': FloatProperty(
            name="赤道半径", default=_D.radius, min=0.02, soft_max=5.0, **options),
        'height': FloatProperty(
            name="总高", default=_D.height, min=0.02, soft_max=6.0, **options),
        'lobes': IntProperty(
            name="瓣数", default=_D.lobes, min=3, max=64,
            description="南瓜的分瓣数量", **options),
        'lobe_depth': FloatProperty(
            name="瓣的沟深", default=_D.lobe_depth, min=0.0, max=0.6,
            description="瓣与瓣之间凹进去多深（占半径比例）", **options),
        'lobe_twist': FloatProperty(
            name="瓣的扭曲", default=_D.lobe_twist, min=-90.0, max=90.0,
            description="从底部到顶部，瓣绕轴扭转的角度", **options),

        'top_dip': FloatProperty(
            name="顶部凹陷", default=_D.top_dip, min=0.0, max=0.8,
            description="瓜顶往里凹的深度（占半径比例）", **options),
        'bottom_dip': FloatProperty(
            name="底部凹陷", default=_D.bottom_dip, min=0.0, max=0.6,
            description="瓜底往里凹的深度", **options),
        'belly': FloatProperty(
            name="腹部饱满", default=_D.belly, min=0.05, max=1.0,
            description="0 = 扁圆，1 = 很圆的瓜形", **options),

        'show_stem': BoolProperty(
            name="显示瓜蒂", default=_D.show_stem, **options),
        'stem_radius': FloatProperty(
            name="瓜蒂粗细", default=_D.stem_radius, min=0.001, soft_max=0.5, **options),
        'stem_length': FloatProperty(
            name="瓜蒂长度", default=_D.stem_length, min=0.001, soft_max=2.0, **options),
        'stem_bend': FloatProperty(
            name="瓜蒂弯曲", default=_D.stem_bend, min=-1.0, max=1.0,
            description="瓜蒂向一侧倾斜的程度", **options),
        'stem_flare': FloatProperty(
            name="根部外扩", default=_D.stem_flare, min=0.0, max=2.0,
            description="瓜蒂与瓜顶相接处向外扩开的程度", **options),

        'segments': IntProperty(
            name="环向段数", default=_D.segments, min=16, soft_max=384,
            description="一圈的分段数；每瓣至少要 4 段才看得出瓣", **options),
        'rings': IntProperty(
            name="纵向段数", default=_D.rings, min=6, soft_max=200, **options),
        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


class PumpkinSettings(PropertyGroup):
    """存在物体上的南瓜参数。"""

    __annotations__ = {**pumpkin_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_pumpkin(Operator):
    """参数化生成南瓜，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_pumpkin"
    bl_label = "南瓜"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = pumpkin_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("Pumpkin")
        obj = bpy.data.objects.new("南瓜", mesh)
        context.collection.objects.link(obj)

        settings = live.attach(obj, SETTINGS, self)
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "南瓜没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "南瓜：{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for key, meta in pumpkin_presets.PRESETS.items():
            op = row.operator("meshgen.add_pumpkin", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in pumpkin_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, pumpkin_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="瓜形", icon='MESH_UVSPHERE')
    row = layout.row(align=True)
    row.prop(s, "radius")
    row.prop(s, "height")
    layout.prop(s, "belly")

    layout.separator()
    layout.label(text="瓣", icon='MOD_SIMPLEDEFORM')
    row = layout.row(align=True)
    row.prop(s, "lobes")
    row.prop(s, "lobe_depth")
    layout.prop(s, "lobe_twist")

    layout.separator()
    layout.label(text="顶 / 底", icon='AUTOMERGE_ON')
    row = layout.row(align=True)
    row.prop(s, "top_dip")
    row.prop(s, "bottom_dip")

    layout.separator()
    layout.label(text="瓜蒂", icon='CURVE_PATH')
    layout.prop(s, "show_stem")
    if s.show_stem:
        row = layout.row(align=True)
        row.prop(s, "stem_radius")
        row.prop(s, "stem_length")
        row = layout.row(align=True)
        row.prop(s, "stem_bend")
        row.prop(s, "stem_flare")

    layout.separator()
    row = layout.row(align=True)
    row.prop(s, "segments")
    row.prop(s, "rings")
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(PumpkinSettings)
    bpy.types.Object.meshgen_pumpkin = PointerProperty(type=PumpkinSettings)
    bpy.utils.register_class(MESHGEN_OT_add_pumpkin)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_pumpkin)
    del bpy.types.Object.meshgen_pumpkin
    bpy.utils.unregister_class(PumpkinSettings)
