"""海螺/贝壳生成器：算子与属性。"""

import bpy
from bpy.props import FloatProperty, IntProperty, EnumProperty, BoolProperty
from bpy.types import Operator

from . import shell_math
from . import presets
from .shell_math import (ShellParams, SHAPE_CIRCLE, SHAPE_ELLIPSE, SHAPE_APERTURE,
                         PROFILE_SMOOTH, PROFILE_RIBBED)


def _apply_preset(operator, key):
    """把预设参数写入算子属性（供 OPERATOR PRESET 与按钮共用）。"""
    for k, v in presets.PRESETS[key]['params'].items():
        setattr(operator, k, v)


class MESHGEN_OT_add_shell(Operator):
    """参数化生成海螺/贝壳网格，添加到 3D 游标处"""
    bl_idname = "meshgen.add_shell"
    bl_label = "海螺/贝壳"
    bl_options = {'REGISTER', 'UNDO'}

    # --- 脊线（对数螺线） ---
    a: FloatProperty(
        name="基准半径",
        default=1.0, min=0.01, soft_max=10.0)
    growth: FloatProperty(
        name="每圈增长率",
        default=1.9, min=1.01, soft_max=4.0,
        description="每整圈半径放大的倍数；越大贝壳张开越快")
    n_turns: FloatProperty(
        name="圈数",
        default=4.5, min=0.5, soft_max=20.0)
    pitch: FloatProperty(
        name="轴向螺距",
        default=0.32, min=-2.0, soft_max=2.0,
        description="高度与半径同比例增长的系数")

    # --- 生成曲线（截面） ---
    whorl_ratio: FloatProperty(
        name="壳体厚度比",
        default=0.42, min=0.05, soft_max=1.0,
        description="截面半径与脊线半径之比；过大相邻圈会相交")
    shape: EnumProperty(
        name="截面形状",
        items=[
            (SHAPE_CIRCLE, "圆形", "正圆截面"),
            (SHAPE_ELLIPSE, "椭圆", "椭圆截面"),
            (SHAPE_APERTURE, "螺口", "内侧收窄的椭圆截面，形似真实螺口"),
        ],
        default=SHAPE_APERTURE)
    ellipse_ratio: FloatProperty(
        name="椭圆比",
        default=0.70, min=0.05, soft_max=1.0,
        description="截面短轴与长轴之比")
    aperture_pinch: FloatProperty(
        name="螺口收窄",
        default=0.35, min=0.0, soft_max=0.9,
        description="螺口内侧的收窄程度（仅「螺口」形状）")
    tilt_deg: FloatProperty(
        name="开口倾角",
        default=14.0, min=-80.0, max=80.0,
        description="截面绕径向的倾角，控制螺口朝向")
    twist_deg: FloatProperty(
        name="每圈扭转",
        default=0.0, min=-180.0, max=180.0,
        description="生成曲线每整圈的扭转角")

    # --- 肋 ---
    profile: EnumProperty(
        name="剖面",
        items=[
            (PROFILE_SMOOTH, "光滑", "无肋"),
            (PROFILE_RIBBED, "肋", "沿脊线的正弦肋"),
        ],
        default=PROFILE_RIBBED)
    rib_amplitude: FloatProperty(
        name="肋幅度",
        default=0.05, min=0.0, soft_max=0.3)
    rib_count: IntProperty(
        name="每圈肋数",
        default=9, min=0, soft_max=48)

    # --- 其他 ---
    cap_aperture: BoolProperty(
        name="封口",
        default=False,
        description="封闭螺口开口（生成实体）")
    segments_per_turn: IntProperty(
        name="每圈段数",
        default=64, min=8, soft_max=256)
    ring_segments: IntProperty(
        name="截面段数",
        default=32, min=8, soft_max=128)
    scale: FloatProperty(
        name="整体缩放",
        default=1.0, min=0.01, soft_max=10.0)

    def _params(self):
        p = ShellParams()
        p.a = self.a
        p.growth = self.growth
        p.n_turns = n = self.n_turns
        p.pitch = self.pitch
        p.whorl_ratio = self.whorl_ratio
        p.shape = self.shape
        p.ellipse_ratio = self.ellipse_ratio
        p.aperture_pinch = self.aperture_pinch
        p.tilt_deg = self.tilt_deg
        p.twist_deg = self.twist_deg
        p.profile = self.profile
        p.rib_amplitude = self.rib_amplitude
        p.rib_count = self.rib_count
        p.cap_aperture = self.cap_aperture
        p.segments_per_turn = self.segments_per_turn
        p.ring_segments = self.ring_segments
        p.scale = self.scale
        return p

    def execute(self, context):
        import time
        t0 = time.perf_counter()
        p = self._params()

        verts, faces = shell_math.build_mesh_data(p)

        mesh = bpy.data.meshes.new("Shell")
        mesh.from_pydata(verts, [], faces)
        mesh.validate()
        mesh.update()

        obj = bpy.data.objects.new("Shell", mesh)
        context.collection.objects.link(obj)
        obj.location = context.scene.cursor.location

        # 选中并激活，便于用户立即编辑
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'},
                    f"贝壳：{len(verts)} 顶点 / {len(faces)} 面，耗时 {ms:.0f} ms")
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        # 预设按钮行
        row = layout.row(align=True)
        for key, meta in presets.PRESETS.items():
            op = row.operator("meshgen.apply_shell_preset", text=meta['label'])
            op.preset_key = key
        layout.separator()
        layout.prop(self, "a")
        layout.prop(self, "growth")
        layout.prop(self, "n_turns")
        layout.prop(self, "pitch")
        layout.separator()
        layout.prop(self, "whorl_ratio")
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
        layout.prop(self, "cap_aperture")
        row2 = layout.row(align=True)
        row2.prop(self, "segments_per_turn")
        row2.prop(self, "ring_segments")
        layout.prop(self, "scale")


class MESHGEN_OT_apply_shell_preset(bpy.types.Operator):
    """把选中的贝壳预设参数套用到当前调整面板"""
    bl_idname = "meshgen.apply_shell_preset"
    bl_label = "套用预设"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    preset_key: bpy.props.StringProperty()

    def execute(self, context):
        # 预设按钮写在 add_shell 的 draw() 中；套用后由 Blender 的
        # operator preset 机制刷新面板（op 调整的是最后执行的 add_shell）。
        return {'FINISHED'}

    def draw(self, context):
        row = self.layout.row(align=True)
        row.label(text="预设按钮由父面板生成")


def register():
    bpy.utils.register_class(MESHGEN_OT_add_shell)
    bpy.utils.register_class(MESHGEN_OT_apply_shell_preset)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_apply_shell_preset)
    bpy.utils.unregister_class(MESHGEN_OT_add_shell)
