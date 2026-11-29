"""多角星生成器。

- 算子 meshgen.add_star：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 StarSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 star_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import FloatProperty, IntProperty, PointerProperty
from bpy.types import Operator, PropertyGroup

from . import live, star_math, star_presets
from .star_math import StarParams

SETTINGS = "meshgen_star"    # 参数组在物体上的属性名
KIND = 'STAR'

_D = StarParams()

# 套用预设时保持当前值的参数：只有显示与缩放。
PRESET_KEEP = ("scale",)


def star_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        'points': IntProperty(
            name="角数", default=_D.points, min=3, max=64,
            description="星形的角数", **options),
        'outer_radius': FloatProperty(
            name="外角半径", default=_D.outer_radius, min=0.01, soft_max=10.0, **options),
        'inner_ratio': FloatProperty(
            name="内角半径比", default=_D.inner_ratio, min=0.02, max=0.98,
            description="内角半径与外角半径之比；越小角越尖长", **options),
        'depth': FloatProperty(
            name="厚度", default=_D.depth, min=0.001, soft_max=2.0, **options),
        'bevel': FloatProperty(
            name="倒角", default=_D.bevel, min=0.0, max=0.95,
            description="倒角占厚度与半径的比例；0 为纯挤出（平顶平底）", **options),
        'bevel_segments': IntProperty(
            name="倒角圈数", default=_D.bevel_segments, min=0, max=8,
            description="倒角的细分圈数；0 与倒角=0 等价，越大越圆", **options),
        'point_lift': FloatProperty(
            name="角尖抬升", default=_D.point_lift, min=-1.0, soft_max=1.0,
            description="每个外角比内角额外抬起的高度；0 为平顶", **options),
        'center_bulge': FloatProperty(
            name="中心隆起", default=_D.center_bulge, min=0.0, soft_max=2.0,
            description="顶面中心向上鼓起的量；0 为平顶。大于 0 时顶面做成圆润穹顶，"
                        "像压出来的徽章或缎带结的鼓起", **options),
        'twist': FloatProperty(
            name="旋转 (°)", default=_D.twist, min=-180.0, max=180.0, **options),
        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, StarParams, star_math.build_star,
                 star_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, StarParams, star_math.build_star,
                        star_math.count_vertices)


class StarSettings(PropertyGroup):
    """存在物体上的多角星参数。"""

    __annotations__ = {**star_props(update=_changed), **live.internal_props()}

class MESHGEN_OT_add_star(Operator):
    """参数化生成多角星，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_star"
    bl_label = "多角星"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = star_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("Star")
        obj = bpy.data.objects.new("Star", mesh)
        context.collection.objects.link(obj)

        settings = live.attach(obj, SETTINGS, self)
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "多角星没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "多角星：{} 角，{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            settings.points, len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for key, meta in star_presets.PRESETS.items():
            op = row.operator("meshgen.add_star", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in star_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, star_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="形状", icon='MESH_CIRCLE')
    row = layout.row(align=True)
    row.prop(s, "points")
    row.prop(s, "inner_ratio")
    layout.prop(s, "outer_radius")

    layout.separator()
    layout.label(text="厚度与倒角", icon='MOD_BEVEL')
    layout.prop(s, "depth")
    layout.prop(s, "bevel")
    if s.bevel > 0.0:
        layout.prop(s, "bevel_segments")
        layout.prop(s, "point_lift")
    layout.prop(s, "center_bulge")

    layout.separator()
    row = layout.row(align=True)
    row.prop(s, "twist")
    row.prop(s, "scale")


def register():
    bpy.utils.register_class(StarSettings)
    bpy.types.Object.meshgen_star = PointerProperty(type=StarSettings)
    bpy.utils.register_class(MESHGEN_OT_add_star)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_star)
    del bpy.types.Object.meshgen_star
    bpy.utils.unregister_class(StarSettings)
