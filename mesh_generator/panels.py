"""N 面板（3D 视图侧栏 > 网格生成器）。

上方随时可以新建。选中的物体是本插件生成的时，下面显示它的预设和参数，
一改动就原地重建网格；不是的话只有新建按钮和一句提示。

边界褶边（frill_generator）单独一段：生成按钮只在编辑模式下可点，
参数区在编辑模式下也可调（bmesh 增量重挂是官方支持的编辑模式更新路径）。
"""

import json

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator, Panel

from . import (bow_generator, fan_generator, frill_generator, frill_presets, gem_generator,
               hotreload, live, shell_generator, skirt_generator, star_generator,
               umbrella_generator, wave_generator)
from .frill_generator import FrillParams as _FrillParams

_MODULES = (shell_generator, skirt_generator, bow_generator, star_generator,
            gem_generator, fan_generator, umbrella_generator)
_ATTRS = tuple(module.SETTINGS for module in _MODULES)          # 参数组在物体上的属性名
_BY_ATTR = {module.SETTINGS: module for module in _MODULES}     # 属性名 -> 生成器
_BY_KIND = {module.KIND: module for module in _MODULES}         # 类型 -> 生成器


def _owner(obj):
    """物体对应的生成器模块；不是本插件生成的返回 None。"""
    attr = live.settings_attr(obj, *_ATTRS)
    return None if attr is None else _BY_ATTR[attr]


def frill_defaults():
    """边界褶边各参数的默认值（套预设时其余参数回到默认，结果确定）。"""
    base = _FrillParams()
    return [(name, getattr(base, name)) for name in _FrillParams.__slots__]


def draw_new(layout):
    row = layout.row(align=True)
    row.operator("meshgen.add_shell", text="海螺/贝壳", icon='ADD')
    row.operator("meshgen.add_ruffle_skirt", text="褶边裙子", icon='ADD')
    row = layout.row(align=True)
    row.operator("meshgen.add_bow", text="蝴蝶结", icon='ADD')
    row.operator("meshgen.add_star", text="多角星", icon='ADD')
    row.operator("meshgen.add_gem", text="宝石", icon='ADD')
    row = layout.row(align=True)
    row.operator("meshgen.add_fan", text="折扇", icon='ADD')
    row.operator("meshgen.add_umbrella", text="雨伞", icon='ADD')


def draw_wave(layout, context, obj):
    """波浪化一段：选中一排边，把那些点推成正弦波浪（不新增几何）。"""
    layout.separator()
    layout.label(text="波浪化边", icon='RNDCURVE')

    if context.mode != 'EDIT_MESH':
        layout.label(text="编辑模式下选中一排边（或 Alt+点击选中一整圈），再点波浪化",
                     icon='INFO')
        return

    settings = obj.meshgen_wave if obj is not None and obj.type == 'MESH' else None
    if settings is not None and settings.is_generated:
        # 已有关联：显示参数与固定/清除
        body = layout.column()
        wave_generator.draw_params(body, settings)
        n_pts = 0
        try:
            n_pts = len(json.loads(settings.wave_data).get("coords", []))
        except (AttributeError, ValueError):
            pass
        n_loop = n_pts or 0
        if n_pts:
            closed = True
            try:
                closed = bool(json.loads(settings.wave_data).get("closed", True))
            except (AttributeError, ValueError):
                pass
            info = wave_generator.wave_math.wave_info(settings, n_pts, closed)
            layout.label(text="这条边上有 {} 个点，{} 峰 + {} 谷，每段 {:.1f} 个点".format(
                n_pts, info['bumps'] // 2, info['bumps'] // 2, info['per_bump']),
                icon='INFO')
            for note in info['notes']:
                layout.label(text=note, icon='ERROR')
        if settings.rebuild_error:
            layout.label(text=settings.rebuild_error, icon='ERROR')
        row = layout.row(align=True)
        row.operator("meshgen.wave_fix", text="固定形状", icon='CHECKMARK')
        row.operator("meshgen.wave_clear", text="恢复原始", icon='LOOP_BACK')
    else:
        layout.operator("meshgen.wave_edges", text="把选中的边波浪化", icon='ADD')


def draw_frill(layout, context, obj):
    """边界褶边一段：生成按钮 + 关联中褶边的参数。"""
    layout.separator()
    layout.label(text="边界褶边", icon='MOD_SIMPLEDEFORM')

    if context.mode != 'EDIT_MESH':
        layout.label(text="编辑模式下选中一段连续的边（Alt+点击可选一整圈），再点生成",
                     icon='INFO')
        return

    layout.operator("meshgen.add_frill", text="从选中的边生成", icon='ADD')
    if obj is None or obj.type != 'MESH':
        return
    settings = obj.meshgen_frill
    if not settings.is_generated:
        layout.label(text="这个物体上还没有关联中的褶边", icon='INFO')
        return

    try:
        data = json.loads(settings.loop_data)
        n_loop = len(data["indices"])
        closed = data.get("closed", True)
    except (AttributeError, ValueError, KeyError):
        layout.label(text="边界记录缺失：请解除后重新生成", icon='ERROR')
        return

    row = layout.row(align=True)
    for key, meta in frill_presets.PRESETS.items():
        op = row.operator("meshgen.apply_preset", text=meta['label'])
        op.kind = frill_generator.KIND
        op.preset = key
    body = layout.column()
    frill_generator.draw_params(body, settings, n_loop, closed)

    if settings.rebuild_error:
        layout.label(text=settings.rebuild_error, icon='ERROR')
    layout.operator("meshgen.detach_frill", text="解除这条褶边的关联（保留几何）", icon='X')
    layout.operator("meshgen.delete_frill", text="删除这条褶边（删掉几何）", icon='TRASH')


class VIEW3D_PT_mesh_generator(Panel):
    bl_idname = "VIEW3D_PT_mesh_generator"
    bl_label = "网格生成器"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "网格生成器"

    def draw(self, context):
        layout = self.layout
        draw_new(layout)
        # 开发时改完代码，点这里即可重载，不用重启 Blender
        hotreload.draw_reload(layout)

        obj = context.active_object
        module = _owner(obj)
        if module is not None:
            layout.separator()
            layout.label(text=obj.name, icon='OBJECT_DATA')
            editable = obj.mode == 'OBJECT'
            if not editable:
                # 编辑 / 雕刻等模式下不能从 Python 改网格
                layout.label(text="回到物体模式后才能调参数", icon='INFO')
            body = layout.column()
            body.enabled = editable

            settings = getattr(obj, module.SETTINGS)
            module.draw_presets(body)
            body.separator()
            module.draw_params(body, settings)

            if settings.rebuild_error:
                layout.label(text=settings.rebuild_error, icon='ERROR')
            layout.separator()
            layout.operator("meshgen.detach", text="解除参数关联", icon='X')
        elif obj is not None and obj.mode == 'OBJECT':
            layout.label(text="选中的物体不是本插件生成的", icon='INFO')

        draw_frill(layout, context, obj)
        draw_wave(layout, context, obj)


def apply_frill_preset(obj, key):
    """把边界褶边预设套到关联中的褶边上：其余参数回默认，再写入预设列出的项。

    即使参数恰好与当前值相同（regenerate 因无改动不重挂），也要把上一次的错误清掉——
    套预设成功就不该继续显示旧错误。
    """
    settings = obj.meshgen_frill
    with live.suspended():
        for name, default in frill_defaults():
            setattr(settings, name, default)
        for name, value in frill_presets.PRESETS[key]['params'].items():
            setattr(settings, name, value)
    frill_generator.regenerate(obj)
    if settings.is_generated and not settings.rebuild_error:
        settings.rebuild_error = ""


class MESHGEN_OT_apply_preset(Operator):
    """把预设的参数套用到选中的物体上：形状参数换成预设的，尺寸和细分保持不变"""
    bl_idname = "meshgen.apply_preset"
    bl_label = "套用预设"
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(
        items=[(shell_generator.KIND, "海螺/贝壳", ""), (skirt_generator.KIND, "褶边裙子", ""),
               (bow_generator.KIND, "蝴蝶结", ""), (star_generator.KIND, "多角星", ""),
               (gem_generator.KIND, "宝石", ""),
               (fan_generator.KIND, "折扇", ""), (umbrella_generator.KIND, "雨伞", ""),
               (frill_generator.KIND, "边界褶边", "")])
    preset: StringProperty()

    def execute(self, context):
        obj = context.active_object
        if obj is None:
            self.report({'WARNING'}, "请先选中一个本插件生成的物体")
            return {'CANCELLED'}
        if self.kind == frill_generator.KIND:
            if not obj.meshgen_frill.is_generated:
                self.report({'WARNING'}, "这个物体上没有关联中的边界褶边")
                return {'CANCELLED'}
            apply_frill_preset(obj, self.preset)
            return {'FINISHED'}
        if live.settings_attr(obj, *_ATTRS) is None:
            self.report({'WARNING'}, "请先选中一个本插件生成的物体")
            return {'CANCELLED'}
        module = _BY_KIND[self.kind]
        if live.settings_attr(obj, module.SETTINGS) is None:
            self.report({'WARNING'}, "选中的物体不是这一类")
            return {'CANCELLED'}
        module.apply_preset(obj, self.preset)
        return {'FINISHED'}


class MESHGEN_OT_detach(Operator):
    """去掉物体上的参数关联。之后它是普通网格，不再随参数重建，手动编辑不会被覆盖"""
    bl_idname = "meshgen.detach"
    bl_label = "解除参数关联"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        if live.settings_attr(obj, *_ATTRS) is None:
            self.report({'WARNING'}, "选中的物体不是本插件生成的")
            return {'CANCELLED'}
        live.detach(obj, *_ATTRS)
        return {'FINISHED'}


class MESHGEN_OT_detach_frill(Operator):
    """去掉这条褶边的参数关联。褶边面保留为普通网格，手动编辑不再被覆盖"""
    bl_idname = "meshgen.detach_frill"
    bl_label = "解除褶边关联"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        settings = obj.meshgen_frill if obj is not None else None
        if settings is None or not settings.is_generated:
            self.report({'WARNING'}, "没有关联中的边界褶边")
            return {'CANCELLED'}
        # 只清标记与全部内部记录（不能用 property_unset：实测它会崩 Blender）。
        # 必须把 vertex_base / expected_count / loop_data 一起清掉，否则残留的
        # 记录会让下次生成把旧褶边当成原网格，叠出新的一层。
        frill_generator.clear_frill_state(settings)
        return {'FINISHED'}


class MESHGEN_OT_delete_frill(Operator):
    """把这条褶边的几何整个删掉，还原成生成前的网格（想挪位置或在别处重做时用）"""
    bl_idname = "meshgen.delete_frill"
    bl_label = "删除这条褶边"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        settings = obj.meshgen_frill if obj is not None else None
        if settings is None or not settings.loop_data:
            self.report({'WARNING'}, "这个物体上没有可删除的边界褶边")
            return {'CANCELLED'}
        ok, error = frill_generator.delete_frill_geometry(obj, settings)
        if not ok:
            self.report({'ERROR'}, "删除失败：" + error)
            return {'CANCELLED'}
        # 几何已经删干净，记录也彻底清空。
        # （解除关联时才需要保留 orig，供下次生成前清理残留；删除没有残留可清。）
        frill_generator.clear_frill_state(settings)
        with live.suspended():
            settings.loop_data = ""
        return {'FINISHED'}


_classes = (VIEW3D_PT_mesh_generator, MESHGEN_OT_apply_preset, MESHGEN_OT_detach,
           MESHGEN_OT_detach_frill, MESHGEN_OT_delete_frill)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
