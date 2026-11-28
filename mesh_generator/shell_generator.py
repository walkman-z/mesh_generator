"""海螺/贝壳生成器：算子与属性。"""

import time

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from bpy.types import Operator

from . import presets
from . import shell_math
from .shell_math import (PROFILE_RIBBED, PROFILE_SMOOTH, SHAPE_APERTURE, SHAPE_CIRCLE,
                         SHAPE_ELLIPSE, ShellParams)

# 数值属性的默认值统一取自 ShellParams，避免两处各写一份后不一致
_D = ShellParams()


class MESHGEN_OT_add_shell(Operator):
    """参数化生成海螺/贝壳网格，添加到 3D 游标处"""
    bl_idname = "meshgen.add_shell"
    bl_label = "海螺/贝壳"
    bl_options = {'REGISTER', 'UNDO'}

    # --- 脊线（对数螺线） ---
    a: FloatProperty(
        name="基准半径",
        default=_D.a, min=0.01, soft_max=10.0)
    growth: FloatProperty(
        name="每圈增长率",
        default=_D.growth, min=1.01, soft_max=4.0,
        description="每整圈半径放大的倍数；越接近 1 螺层越多、螺塔越细长")
    n_turns: FloatProperty(
        name="圈数",
        default=_D.n_turns, min=0.5, soft_max=20.0)

    # --- 螺环粗细与螺距 ---
    whorl_overlap: FloatProperty(
        name="螺环叠压率",
        default=_D.whorl_overlap, min=0.0, max=0.995,
        description="下一圈螺环的内缘压进上一圈顶面的深度比例；0 时螺塔最高，接近 1 为平面螺")
    pitch: FloatProperty(
        name="轴向螺距",
        default=_D.pitch, min=0.0, soft_max=4.0,
        description="高度与半径之比；0 表示按叠压率自动求出")
    whorl_ratio: FloatProperty(
        name="壳体厚度比",
        default=_D.whorl_ratio, min=0.0, soft_max=1.0,
        description="截面径向半轴与脊线半径之比；0 表示让相邻螺环恰好贴住")

    # --- 生成曲线（截面） ---
    shape: EnumProperty(
        name="截面形状",
        items=[
            (SHAPE_CIRCLE, "圆形", "正圆截面"),
            (SHAPE_ELLIPSE, "椭圆", "椭圆截面"),
            (SHAPE_APERTURE, "螺口", "内侧收窄的椭圆截面"),
        ],
        default=_D.shape)
    ellipse_ratio: FloatProperty(
        name="截面高宽比",
        default=_D.ellipse_ratio, min=0.05, soft_max=4.0,
        description="截面竖直半轴与径向半轴之比；大于 1 时螺环竖长，螺塔更高")
    aperture_pinch: FloatProperty(
        name="螺口收窄",
        default=_D.aperture_pinch, min=0.0, soft_max=0.9,
        description="螺口内侧的收窄程度（仅「螺口」形状）")
    tilt_deg: FloatProperty(
        name="开口倾角",
        default=_D.tilt_deg, min=-80.0, max=80.0,
        description="截面绕径向的倾角，控制螺口朝向")
    twist_deg: FloatProperty(
        name="每圈扭转",
        default=_D.twist_deg, min=-180.0, max=180.0,
        description="生成曲线每整圈的扭转角")

    # --- 肋 ---
    profile: EnumProperty(
        name="剖面",
        items=[
            (PROFILE_SMOOTH, "光滑", "无肋"),
            (PROFILE_RIBBED, "肋", "沿脊线的正弦肋"),
        ],
        default=_D.profile)
    rib_amplitude: FloatProperty(
        name="肋幅度",
        default=_D.rib_amplitude, min=0.0, soft_max=0.3)
    rib_count: IntProperty(
        name="每圈肋数",
        default=_D.rib_count, min=0, soft_max=48)

    # --- 其他 ---
    cap_aperture: BoolProperty(
        name="封口",
        default=_D.cap_aperture,
        description="封闭螺口开口（生成实体）")
    smooth_shade: BoolProperty(
        name="平滑着色",
        default=True,
        description="生成后按面启用平滑着色（贝壳表面为光滑曲面）")
    segments_per_turn: IntProperty(
        name="每圈段数",
        default=_D.segments_per_turn, min=8, soft_max=256)
    ring_segments: IntProperty(
        name="截面段数",
        default=_D.ring_segments, min=8, soft_max=128)
    scale: FloatProperty(
        name="整体缩放",
        default=_D.scale, min=0.01, soft_max=10.0)

    def _params(self):
        p = ShellParams()
        for name in ShellParams.__slots__:
            setattr(p, name, getattr(self, name))
        return p

    def execute(self, context):
        t0 = time.perf_counter()
        p = self._params()

        verts, faces = shell_math.build_mesh_data(p)

        mesh = bpy.data.meshes.new("Shell")
        mesh.from_pydata(verts, [], faces)
        mesh.validate()
        mesh.update()
        if self.smooth_shade:
            for poly in mesh.polygons:
                poly.use_smooth = True

        obj = bpy.data.objects.new("Shell", mesh)
        context.collection.objects.link(obj)
        obj.location = context.scene.cursor.location

        # 选中并激活，便于用户立即编辑
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "贝壳：{} 顶点 / {} 面，厚度比 {:.3f}，螺距 {:.3f}，耗时 {:.0f} ms".format(
            len(verts), len(faces), shell_math.effective_whorl_ratio(p),
            shell_math.effective_pitch(p), ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        # 预设按钮：直接以预设参数调用本算子（Blender 内置 Primitive 的标准模式）。
        # 点击即在游标处新增一个该形态的贝壳，F9 面板可继续微调。
        row = layout.row(align=True)
        for meta in presets.PRESETS.values():
            op = row.operator("meshgen.add_shell", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)
        layout.separator()
        layout.prop(self, "a")
        layout.prop(self, "growth")
        layout.prop(self, "n_turns")
        layout.separator()
        layout.prop(self, "whorl_overlap")
        layout.prop(self, "pitch")
        layout.prop(self, "whorl_ratio")
        layout.separator()
        layout.prop(self, "shape")
        if self.shape != 'CIRCLE':
            layout.prop(self, "ellipse_ratio")
        if self.shape == 'APERTURE':
            layout.prop(self, "aperture_pinch")
        layout.prop(self, "tilt_deg")
        layout.prop(self, "twist_deg")
        layout.separator()
        layout.prop(self, "profile")
        if self.profile == 'RIBBED':
            layout.prop(self, "rib_amplitude")
            layout.prop(self, "rib_count")
        layout.separator()
        row3 = layout.row(align=True)
        row3.prop(self, "cap_aperture")
        row3.prop(self, "smooth_shade")
        row2 = layout.row(align=True)
        row2.prop(self, "segments_per_turn")
        row2.prop(self, "ring_segments")
        layout.prop(self, "scale")


def register():
    bpy.utils.register_class(MESHGEN_OT_add_shell)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_shell)
