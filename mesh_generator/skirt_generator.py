"""褶边裙子生成器：算子与属性。"""

import time

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from bpy.types import Operator

from . import ruffle_math
from . import skirt_presets
from .ruffle_math import RuffleParams, TRANSITION_TRI, TRANSITION_QUAD

# 数值属性的默认值统一取自 RuffleParams，避免两处各写一份后不一致
_D = RuffleParams()


class MESHGEN_OT_add_ruffle_skirt(Operator):
    """参数化生成带褶边（荷叶边）的裙子网格，添加到 3D 游标处"""
    bl_idname = "meshgen.add_ruffle_skirt"
    bl_label = "褶边裙子"
    bl_options = {'REGISTER', 'UNDO'}

    # --- 裙身 ---
    waist_radius: FloatProperty(name="腰围半径", default=_D.waist_radius, min=0.01, soft_max=5.0)
    hem_radius: FloatProperty(name="裙摆半径", default=_D.hem_radius, min=0.01, soft_max=10.0)
    skirt_length: FloatProperty(name="裙长", default=_D.skirt_length, min=0.001, soft_max=10.0,
                                description="不含腰头和褶边")
    waistband_height: FloatProperty(name="腰头高度", default=_D.waistband_height, min=0.0, soft_max=5.0,
                                    description="0 表示不做腰头")
    flare_power: FloatProperty(name="裙摆曲线", default=_D.flare_power, min=0.2, soft_max=4.0,
                               description="1 = 直筒 A 字；越大下摆越向外张开")
    body_rows: IntProperty(name="裙身行数", default=_D.body_rows, min=1, soft_max=40)
    base_segments: IntProperty(name="基础段数", default=_D.base_segments, min=8, max=1024,
                               description="裙身每圈顶点数；褶边从它的 2 倍起逐级翻倍")

    # --- 褶边 ---
    levels: IntProperty(name="细分级数", default=_D.levels, min=1, max=5,
                        description="褶边顶点数逐级翻倍的次数")
    rows_per_level: IntProperty(name="每级行数", default=_D.rows_per_level, min=1, soft_max=16)
    ruffle_width: FloatProperty(name="褶边宽度", default=_D.ruffle_width, min=0.001, soft_max=5.0)
    flare_seam: FloatProperty(name="缝线处外张角 (°)", default=_D.flare_seam, min=0.0, max=180.0,
                              description="褶边在缝线处与竖直下垂方向的夹角，90 为水平向外")
    flare_edge: FloatProperty(name="自由边外张角 (°)", default=_D.flare_edge, min=0.0, max=180.0,
                              description="褶边在自由边处与竖直下垂方向的夹角")
    row_bias: FloatProperty(name="行距偏向缝线", default=_D.row_bias, min=0.2, soft_max=4.0,
                            description="大于 1 时缝线一侧的行更密")
    transition: EnumProperty(
        name="过渡带",
        items=[
            (TRANSITION_TRI, "三角 + 四边", "每个粗环顶点下方一个三角和一个四边"),
            (TRANSITION_QUAD, "全四边", "全部为四边形；基础段数须为偶数"),
        ],
        default=TRANSITION_TRI)

    # --- 波浪 ---
    waves_big: IntProperty(name="大周期数", default=_D.waves_big, min=1, max=512,
                           description="大波一圈的数量，会吸附到基础段数 2 倍的约数上")
    amp_big: FloatProperty(name="大波幅度", default=_D.amp_big, min=0.0, soft_max=1.0,
                           description="大波在自由边处的幅度")
    phase_big: FloatProperty(name="大波相位 (°)", default=_D.phase_big, min=-360.0, max=360.0)
    big_power: FloatProperty(name="大波增长指数", default=_D.big_power, min=0.1, soft_max=4.0,
                             description="幅度从缝线到自由边的增长曲线，越大越集中在自由边")
    waves_small: IntProperty(name="小周期数", default=_D.waves_small, min=0, max=2048,
                             description="细齿一圈的数量，0 表示不加小周期")
    amp_small: FloatProperty(name="小波幅度", default=_D.amp_small, min=0.0, soft_max=1.0,
                             description="小波在自由边处的幅度")
    phase_small: FloatProperty(name="小波相位 (°)", default=_D.phase_small, min=-360.0, max=360.0)
    small_seam: FloatProperty(name="小波缝线保留", default=_D.small_seam, min=0.0, max=1.0,
                              description="小波在缝线处的幅度占自由边幅度的比例")
    jitter: FloatProperty(name="随机起伏", default=_D.jitter, min=0.0, max=1.0,
                          description="每个波的幅度随机加减的比例，0 为严格周期")
    seed: IntProperty(name="随机种子", default=_D.seed)

    # --- 层数 ---
    tiers: IntProperty(name="褶边层数", default=_D.tiers, min=1, max=2)
    tier2_scale: FloatProperty(name="第二层宽度倍数", default=_D.tier2_scale, min=0.1, soft_max=4.0)
    tier2_phase: FloatProperty(name="第二层相位偏移 (°)", default=_D.tier2_phase, min=-360.0, max=360.0)

    # --- 其他 ---
    smooth_shade: BoolProperty(name="平滑着色", default=True)
    scale: FloatProperty(name="整体缩放", default=_D.scale, min=0.001, soft_max=10.0)

    def execute(self, context):
        t0 = time.perf_counter()
        p = RuffleParams()
        for name in RuffleParams.__slots__:
            setattr(p, name, getattr(self, name))

        verts, faces, info = ruffle_math.build_skirt(p)

        mesh = bpy.data.meshes.new("RuffleSkirt")
        mesh.from_pydata(verts, [], faces)
        mesh.validate()
        mesh.update()
        if self.smooth_shade:
            for poly in mesh.polygons:
                poly.use_smooth = True

        obj = bpy.data.objects.new("RuffleSkirt", mesh)
        context.collection.objects.link(obj)
        obj.location = context.scene.cursor.location

        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj

        ms = (time.perf_counter() - t0) * 1000
        self.report({'INFO'}, "褶边裙子：{} 顶点 / {} 面，大周期 {}，小周期 {}，耗时 {:.0f} ms".format(
            len(verts), len(faces), info['waves_big'], info['waves_small'] or '无', ms))
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        # 预设按钮：直接以预设参数调用本算子（与海螺生成器的做法一致）
        row = layout.row(align=True)
        for meta in skirt_presets.PRESETS.values():
            op = row.operator("meshgen.add_ruffle_skirt", text=meta['label'])
            for k, v in meta['params'].items():
                setattr(op, k, v)

        layout.separator()
        layout.label(text="裙身", icon='MESH_CIRCLE')
        layout.prop(self, "waist_radius")
        layout.prop(self, "hem_radius")
        layout.prop(self, "skirt_length")
        layout.prop(self, "waistband_height")
        layout.prop(self, "flare_power")
        row = layout.row(align=True)
        row.prop(self, "body_rows")
        row.prop(self, "base_segments")

        layout.separator()
        layout.label(text="褶边", icon='MOD_SIMPLEDEFORM')
        layout.prop(self, "ruffle_width")
        row = layout.row(align=True)
        row.prop(self, "flare_seam")
        row.prop(self, "flare_edge")
        row = layout.row(align=True)
        row.prop(self, "levels")
        row.prop(self, "rows_per_level")
        layout.prop(self, "row_bias")
        layout.prop(self, "transition")

        layout.separator()
        layout.label(text="波浪", icon='RNDCURVE')
        row = layout.row(align=True)
        row.prop(self, "waves_big")
        row.prop(self, "amp_big")
        layout.prop(self, "big_power")
        layout.prop(self, "phase_big")
        row = layout.row(align=True)
        row.prop(self, "waves_small")
        row.prop(self, "amp_small")
        if self.waves_small > 0:
            layout.prop(self, "small_seam")
            layout.prop(self, "phase_small")
        row = layout.row(align=True)
        row.prop(self, "jitter")
        if self.jitter > 0.0:
            row.prop(self, "seed")

        layout.separator()
        layout.label(text="层数", icon='LAYER_ACTIVE')
        layout.prop(self, "tiers")
        if self.tiers >= 2:
            layout.prop(self, "tier2_scale")
            layout.prop(self, "tier2_phase")

        layout.separator()
        layout.prop(self, "smooth_shade")
        layout.prop(self, "scale")


def register():
    bpy.utils.register_class(MESHGEN_OT_add_ruffle_skirt)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_add_ruffle_skirt)
