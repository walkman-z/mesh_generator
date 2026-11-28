"""海螺/贝壳生成器。

- 算子 meshgen.add_shell：添加菜单与 F9 面板用，每次新建一个物体；
- 参数组 ShellSettings：存在物体上，在 N 面板里实时调整，一改动就原地重建网格。
两者的属性来自同一个函数 shell_props()，名字、默认值、范围、提示文字只有一份。
"""

import math
import time

import bpy
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty)
from bpy.types import Operator, PropertyGroup

from . import live, presets, shell_math
from .shell_math import (PROFILE_RIBBED, PROFILE_SMOOTH, SHAPE_APERTURE, SHAPE_CIRCLE,
                         SHAPE_ELLIPSE, TIP_TURNS, ShellParams)

SETTINGS = "meshgen_shell"   # 参数组在物体上的属性名
KIND = 'SHELL'

_D = ShellParams()

# 套用预设时保持当前值的参数：尺寸、细分、显示。其余参数回到默认值，
# 再写入预设列出的项，这样预设的结果是确定的。
PRESET_KEEP = ("a", "scale", "segments_per_turn", "ring_segments", "smooth_shade",
               "cap_aperture")


def shell_props(update=None):
    """属性的唯一定义。update 是参数组的改动回调，算子不需要。"""
    options = {} if update is None else {"update": update}
    return {
        # --- 螺旋 ---
        'a': FloatProperty(
            name="基准半径", default=_D.a, min=0.01, soft_max=10.0, **options),
        'growth': FloatProperty(
            name="每圈增长率", default=_D.growth, min=1.01, soft_max=4.0,
            description="每整圈半径放大的倍数；越接近 1 螺层越多、螺塔越细长", **options),
        'n_turns': FloatProperty(
            name="圈数", default=_D.n_turns, min=0.5, soft_max=20.0, **options),

        # --- 螺环粗细与螺距 ---
        'whorl_overlap': FloatProperty(
            name="螺环叠压率", default=_D.whorl_overlap, min=0.0, max=0.995,
            description="下一圈螺环的内缘压进上一圈顶面的深度比例；0 时螺塔最高，接近 1 为平面螺",
            **options),
        'pitch': FloatProperty(
            name="轴向螺距", default=_D.pitch, min=0.0, soft_max=4.0,
            description="高度与半径之比；0 表示按叠压率自动求出", **options),
        'whorl_ratio': FloatProperty(
            name="壳体厚度比", default=_D.whorl_ratio, min=0.0, soft_max=1.0,
            description="截面径向半轴与脊线半径之比；0 表示让相邻螺环嵌合", **options),

        # --- 生成曲线（截面） ---
        'shape': EnumProperty(
            name="截面形状",
            items=[
                (SHAPE_CIRCLE, "圆形", "正圆截面"),
                (SHAPE_ELLIPSE, "椭圆", "椭圆截面"),
                (SHAPE_APERTURE, "螺口", "内侧收窄的椭圆截面"),
            ],
            default=_D.shape, **options),
        'ellipse_ratio': FloatProperty(
            name="截面高宽比", default=_D.ellipse_ratio, min=0.05, soft_max=4.0,
            description="截面竖直半轴与径向半轴之比；大于 1 时螺环竖长，螺塔更高", **options),
        'aperture_pinch': FloatProperty(
            name="螺口收窄", default=_D.aperture_pinch, min=0.0, soft_max=0.9,
            description="螺口内侧的收窄程度（仅「螺口」形状）", **options),
        'tilt_deg': FloatProperty(
            name="开口倾角", default=_D.tilt_deg, min=-80.0, max=80.0,
            description="截面绕径向的倾角，控制螺口朝向", **options),
        'twist_deg': FloatProperty(
            name="每圈扭转", default=_D.twist_deg, min=-180.0, max=180.0,
            description="生成曲线每整圈的扭转角", **options),

        # --- 肋 ---
        'profile': EnumProperty(
            name="剖面",
            items=[
                (PROFILE_SMOOTH, "光滑", "无肋"),
                (PROFILE_RIBBED, "肋", "沿脊线的正弦肋"),
            ],
            default=_D.profile, **options),
        'rib_amplitude': FloatProperty(
            name="肋幅度", default=_D.rib_amplitude, min=0.0, soft_max=0.3, **options),
        'rib_count': IntProperty(
            name="每圈肋数", default=_D.rib_count, min=0, soft_max=48, **options),

        # --- 其他 ---
        'cap_aperture': BoolProperty(
            name="封口", default=_D.cap_aperture,
            description="封闭螺口，得到闭合的网格", **options),
        'smooth_shade': BoolProperty(
            name="平滑着色", default=True,
            description="按面启用平滑着色（贝壳表面为光滑曲面）", **options),
        'segments_per_turn': IntProperty(
            name="每圈段数", default=_D.segments_per_turn, min=8, soft_max=256, **options),
        'ring_segments': IntProperty(
            name="截面段数", default=_D.ring_segments, min=8, soft_max=128, **options),
        'scale': FloatProperty(
            name="整体缩放", default=_D.scale, min=0.01, soft_max=10.0, **options),
    }


def count_vertices(p):
    """build_mesh_data 会生成的顶点数，用来在开始计算前拦住过高的细分。"""
    n_theta = max(8, math.ceil((p.n_turns + TIP_TURNS) * p.segments_per_turn))
    return (n_theta + 1) * max(8, p.ring_segments) + 1 + (1 if p.cap_aperture else 0)


def regenerate(obj):
    """按物体上存的参数原地重建网格。"""
    return live.rebuild(obj, SETTINGS, ShellParams, shell_math.build_mesh_data, count_vertices)


def _changed(self, context):
    regenerate(self.id_data)


class ShellSettings(PropertyGroup):
    """存在物体上的海螺参数。"""

    __annotations__ = {**shell_props(update=_changed), **live.internal_props()}


class MESHGEN_OT_add_shell(Operator):
    """参数化生成海螺/贝壳网格，添加到 3D 游标处；之后可在 N 面板里实时调参"""
    bl_idname = "meshgen.add_shell"
    bl_label = "海螺/贝壳"
    bl_options = {'REGISTER', 'UNDO'}

    __annotations__ = shell_props()

    def execute(self, context):
        t0 = time.perf_counter()
        mesh = bpy.data.meshes.new("Shell")
        obj = bpy.data.objects.new("Shell", mesh)
        context.collection.objects.link(obj)

        # 参数先存到物体上，再按存下来的参数重建：F9 面板与 N 面板走的是同一条路
        settings = live.attach(obj, SETTINGS, self)
        if not regenerate(obj):
            error = settings.rebuild_error or "未知原因"
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            self.report({'ERROR'}, "海螺/贝壳没有生成：" + error)
            return {'CANCELLED'}

        obj.location = context.scene.cursor.location

        # 选中并激活：N 面板随即显示它的参数
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "海螺/贝壳：{} 顶点 / {} 面，耗时 {:.0f} ms".format(
            len(mesh.vertices), len(mesh.polygons), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        # 预设按钮：直接以预设参数调用本算子（Blender 内置 Primitive 的标准模式），
        # 点击即新建一个该形态的贝壳。
        row = layout.row(align=True)
        for key, meta in presets.PRESETS.items():
            op = row.operator("meshgen.add_shell", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        draw_params(layout, self)


def draw_presets(layout):
    """N 面板里的预设按钮：套用到选中的物体上。"""
    row = layout.row(align=True)
    for key, meta in presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = KIND
        op.preset = key


def apply_preset(obj, key):
    """把预设套到一个已生成的物体上：写参数，重建一次。"""
    settings = getattr(obj, SETTINGS)
    live.store(settings, live.preset_values(settings, presets.PRESETS[key]['params'], PRESET_KEEP))
    regenerate(obj)


def draw_params(layout, s):
    """参数控件。s 是算子实例或物体上的参数组，属性名相同。"""
    layout.prop(s, "a")
    layout.prop(s, "growth")
    layout.prop(s, "n_turns")
    layout.separator()
    layout.prop(s, "whorl_overlap")
    layout.prop(s, "pitch")
    layout.prop(s, "whorl_ratio")
    layout.separator()
    layout.prop(s, "shape")
    if s.shape != 'CIRCLE':
        layout.prop(s, "ellipse_ratio")
    if s.shape == 'APERTURE':
        layout.prop(s, "aperture_pinch")
    layout.prop(s, "tilt_deg")
    layout.prop(s, "twist_deg")
    layout.separator()
    layout.prop(s, "profile")
    if s.profile == 'RIBBED':
        layout.prop(s, "rib_amplitude")
        layout.prop(s, "rib_count")
    layout.separator()
    row = layout.row(align=True)
    row.prop(s, "cap_aperture")
    row.prop(s, "smooth_shade")
    row = layout.row(align=True)
    row.prop(s, "segments_per_turn")
    row.prop(s, "ring_segments")
    layout.prop(s, "scale")


def register():
    bpy.utils.register_class(ShellSettings)
    bpy.types.Object.meshgen_shell = PointerProperty(type=ShellSettings)
    bpy.utils.register_class(MESHGEN_OT_add_shell)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_shell)
    del bpy.types.Object.meshgen_shell
    bpy.utils.unregister_class(ShellSettings)
