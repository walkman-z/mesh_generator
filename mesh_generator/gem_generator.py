"""宝石生成器：真实刻面宝石（冠部 + 腰部 + 亭部）。

- 算子 meshgen.add_gem：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 GemSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 gem_props()，名字、默认值、范围、提示文字只有一份。
"""

import time

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty)
from bpy.types import Operator, PropertyGroup

from . import gem_math, gem_presets, live
from .gem_math import GemParams

SETTINGS = "meshgen_gem"     # 参数组在物体上的属性名
KIND = 'GEM'

_D = GemParams()

# 套用预设时保持当前值的参数：只有显示与缩放。
PRESET_KEEP = ("scale",)


def _changed(self, context):
    live.rebuild(self.id_data, SETTINGS, GemParams, gem_math.build_gem,
                 gem_math.count_vertices)


def regenerate(obj):
    """按物体上存的参数重建网格。返回是否成功。"""
    return live.rebuild(obj, SETTINGS, GemParams, gem_math.build_gem,
                        gem_math.count_vertices)


def gem_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        'shape': EnumProperty(
            name="切割形状",
            items=[
                ('ROUND', "圆形", "经典圆形明亮式切割的基础轮廓"),
                ('OVAL', "椭圆", "沿一个方向拉长的椭圆"),
                ('SQUARE', "方形", "圆角方形（公主方的基础）"),
                ('OCTAGON', "八角", "八边形轮廓，祖母绿式的基础"),
            ],
            default=_D.shape, **options),
        'sides': IntProperty(
            name="主刻面数", default=_D.sides, min=4, max=64,
            description="冠部与亭部的主刻面棱数，8 是圆形明亮式常用的值", **options),
        'girdle_radius': FloatProperty(
            name="腰部半径", default=_D.girdle_radius, min=0.01, soft_max=5.0, **options),

        'crown_style': EnumProperty(
            name="冠部形态",
            items=[
                ('TABLE', "平顶台面", "平坦的台面 + 一圈斜面刻面，明亮式的做法"),
                ('DOME', "蛋面穹顶", "没有台面，顶部圆滑鼓起——欧泊、绿松石、翡翠的素面打磨"),
            ],
            default=_D.crown_style, **options),
        'table_size': FloatProperty(
            name="台面大小", default=_D.table_size, min=0.05, max=0.95,
            description="台面半径与腰部半径之比；越大顶面越平、冠部越矮", **options),
        'crown_height': FloatProperty(
            name="冠部高度", default=_D.crown_height, min=0.0, soft_max=2.0,
            description="0 表示由冠部角度自动推算", **options),
        'crown_angle': FloatProperty(
            name="冠部角度 (°)", default=_D.crown_angle, min=1.0, max=89.0,
            description="冠部刻面与水平的夹角；冠部高度为 0 时用它推算高度", **options),
        'crown_facets': IntProperty(
            name="冠部刻面圈数", default=_D.crown_facets, min=1, max=12,
            description="平顶时 1 = 台面到腰部一圈刻面，2 以上中间多几圈过渡；"
                        "蛋面穹顶时圈数越多越圆滑", **options),

        'girdle_height': FloatProperty(
            name="腰部厚度", default=_D.girdle_height, min=0.0, soft_max=0.3,
            description="腰部最宽处那圈薄边的高度；0 表示收成一条棱", **options),

        'pavilion_depth': FloatProperty(
            name="亭部深度", default=_D.pavilion_depth, min=0.0, soft_max=3.0,
            description="0 表示由亭部角度自动推算", **options),
        'pavilion_angle': FloatProperty(
            name="亭部角度 (°)", default=_D.pavilion_angle, min=1.0, max=89.0,
            description="亭部刻面与水平的夹角；亭部深度为 0 时用它推算深度", **options),
        'pavilion_style': EnumProperty(
            name="亭部形态",
            items=[
                ('POINTED', "尖底", "锥形收到一个小底尖，明亮式、公主方、椭圆都是这样"),
                ('FLAT', "平底", "阶梯式收窄到底部一个大平面——祖母绿式、阿斯切这类都是平底"),
            ],
            default=_D.pavilion_style, **options),
        'pavilion_facets': IntProperty(
            name="亭部刻面圈数", default=_D.pavilion_facets, min=1, max=12,
            description="1 = 腰部到尖端一圈刻面；2 以上中间多几圈", **options),
        'culet_size': FloatProperty(
            name="底尖大小", default=_D.culet_size, min=0.0, max=0.5,
            description="0 表示收成一点；大于 0 时底部是一个小平面", **options),

        'twist': FloatProperty(
            name="旋转 (°)", default=_D.twist, min=-180.0, max=180.0, **options),
        'smooth_shade': BoolProperty(
            name="平滑着色", default=_D.smooth_shade,
            description="默认关闭。宝石的刻面要平面着色才有硬边反光，"
                        "打开会看起来像一块圆润的塑料", **options),
        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0, **options),
    }


class GemSettings(PropertyGroup):
    """存在物体上的宝石参数。"""

    __annotations__ = {**gem_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_gem(Operator):
    """参数化生成刻面宝石，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_gem"
    bl_label = "宝石"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = gem_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("Gem")
        obj = bpy.data.objects.new("Gem", mesh)
        context.collection.objects.link(obj)

        settings = live.attach(obj, SETTINGS, self)
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "宝石没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "宝石：{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for key, meta in gem_presets.PRESETS.items():
            op = row.operator("meshgen.add_gem", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in gem_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    with live.suspended():
        live.store(settings, live.preset_values(settings, gem_presets.PRESETS[key]['params'],
                                                PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.label(text="轮廓", icon='MESH_CIRCLE')
    layout.prop(s, "shape")
    row = layout.row(align=True)
    row.prop(s, "sides")
    row.prop(s, "girdle_radius")

    layout.separator()
    layout.label(text="冠部（顶部）", icon='TRIA_UP')
    layout.prop(s, "crown_style")
    if s.crown_style == 'TABLE':
        layout.prop(s, "table_size")
    layout.prop(s, "crown_facets")
    layout.prop(s, "crown_height")
    if s.crown_height <= 0.0:
        layout.prop(s, "crown_angle")
    else:
        layout.label(text="冠部高度已指定，角度不再参与计算", icon='INFO')

    layout.separator()
    layout.label(text="腰部", icon='MESH_PLANE')
    layout.prop(s, "girdle_height")

    layout.separator()
    layout.label(text="亭部（底部）", icon='TRIA_DOWN')
    layout.prop(s, "pavilion_style")
    layout.prop(s, "pavilion_facets")
    layout.prop(s, "pavilion_depth")
    if s.pavilion_depth <= 0.0:
        layout.prop(s, "pavilion_angle")
    else:
        layout.label(text="亭部深度已指定，角度不再参与计算", icon='INFO')
    if s.pavilion_style == 'FLAT':
        layout.label(text="平底：底部是一个大平面，底尖大小可再放大它", icon='INFO')
    layout.prop(s, "culet_size")

    layout.separator()
    layout.prop(s, "smooth_shade")
    row = layout.row(align=True)
    row.prop(s, "twist")
    row.prop(s, "scale")


def register():
    bpy.utils.register_class(GemSettings)
    bpy.types.Object.meshgen_gem = PointerProperty(type=GemSettings)
    bpy.utils.register_class(MESHGEN_OT_add_gem)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_gem)
    del bpy.types.Object.meshgen_gem
    bpy.utils.unregister_class(GemSettings)
