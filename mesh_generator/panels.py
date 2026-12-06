"""N 面板（3D 视图侧栏 > 网格生成器）。

上方随时可以新建。选中的物体是本插件生成的时，下面显示它的预设和参数，
一改动就原地重建网格；不是的话只有新建按钮和一句提示。

波浪化边单独一段：只在编辑模式下可用。
"""

import json

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator, Panel

from . import (bolt_generator, bow_generator, button_generator, fan_generator,
               gear_generator, gem_generator, glasses_generator, hotreload, live,
               nut_generator, pumpkin_generator, shell_generator, star_generator,
               umbrella_generator, wave_generator)

_MODULES = (shell_generator, bow_generator, star_generator,
            gem_generator, fan_generator, umbrella_generator,
            gear_generator, bolt_generator, nut_generator, button_generator,
            glasses_generator, pumpkin_generator)
_ATTRS = tuple(module.SETTINGS for module in _MODULES)          # 参数组在物体上的属性名
_BY_ATTR = {module.SETTINGS: module for module in _MODULES}     # 属性名 -> 生成器
_BY_KIND = {module.KIND: module for module in _MODULES}         # 类型 -> 生成器


def _owner(obj):
    """物体对应的生成器模块；不是本插件生成的返回 None。"""
    attr = live.settings_attr(obj, *_ATTRS)
    return None if attr is None else _BY_ATTR[attr]


def draw_new(layout):
    row = layout.row(align=True)
    row.operator("meshgen.add_shell", text="海螺/贝壳", icon='ADD')
    row.operator("meshgen.add_bow", text="蝴蝶结", icon='ADD')
    row = layout.row(align=True)
    row.operator("meshgen.add_star", text="多角星", icon='ADD')
    row.operator("meshgen.add_gem", text="宝石", icon='ADD')
    row = layout.row(align=True)
    row.operator("meshgen.add_fan", text="折扇", icon='ADD')
    row.operator("meshgen.add_umbrella", text="雨伞", icon='ADD')
    row = layout.row(align=True)
    row.operator("meshgen.add_gear", text="齿轮", icon='ADD')
    row.operator("meshgen.add_bolt", text="螺栓", icon='ADD')
    row = layout.row(align=True)
    row.operator("meshgen.add_nut", text="螺母", icon='ADD')
    row.operator("meshgen.add_button", text="纽扣", icon='ADD')
    row = layout.row(align=True)
    row.operator("meshgen.add_glasses", text="眼镜", icon='ADD')
    row.operator("meshgen.add_pumpkin", text="南瓜", icon='ADD')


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

        draw_wave(layout, context, obj)


class MESHGEN_OT_apply_preset(Operator):
    """把预设的参数套用到选中的物体上：形状参数换成预设的，尺寸和细分保持不变"""
    bl_idname = "meshgen.apply_preset"
    bl_label = "套用预设"
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(
        items=[(shell_generator.KIND, "海螺/贝壳", ""),
               (bow_generator.KIND, "蝴蝶结", ""), (star_generator.KIND, "多角星", ""),
               (gem_generator.KIND, "宝石", ""),
               (fan_generator.KIND, "折扇", ""), (umbrella_generator.KIND, "雨伞", ""),
               (gear_generator.KIND, "齿轮", ""), (bolt_generator.KIND, "螺栓", ""),
               (nut_generator.KIND, "螺母", ""), (button_generator.KIND, "纽扣", ""),
               (glasses_generator.KIND, "眼镜", ""),
               (pumpkin_generator.KIND, "南瓜", "")])
    preset: StringProperty()

    def execute(self, context):
        obj = context.active_object
        if obj is None:
            self.report({'WARNING'}, "请先选中一个本插件生成的物体")
            return {'CANCELLED'}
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


_classes = (VIEW3D_PT_mesh_generator, MESHGEN_OT_apply_preset, MESHGEN_OT_detach)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
