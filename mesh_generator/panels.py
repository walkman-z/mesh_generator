"""N 面板（3D 视图侧栏 > 网格生成器）。

上方随时可以新建。选中的物体是本插件生成的时，下面显示它的预设和参数，
一改动就原地重建网格；不是的话只有新建按钮和一句提示。
"""

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator, Panel

from . import live, shell_generator, skirt_generator

_MODULES = (shell_generator, skirt_generator)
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
    row.operator("meshgen.add_ruffle_skirt", text="褶边裙子", icon='ADD')


class VIEW3D_PT_mesh_generator(Panel):
    bl_idname = "VIEW3D_PT_mesh_generator"
    bl_label = "网格生成器"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "网格生成器"

    def draw(self, context):
        layout = self.layout
        draw_new(layout)

        obj = context.active_object
        module = _owner(obj)
        if module is None:
            if obj is not None:
                layout.label(text="选中的物体不是本插件生成的", icon='INFO')
            return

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


class MESHGEN_OT_apply_preset(Operator):
    """把预设的参数套用到选中的物体上：形状参数换成预设的，尺寸和细分保持不变"""
    bl_idname = "meshgen.apply_preset"
    bl_label = "套用预设"
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(
        items=[(shell_generator.KIND, "海螺/贝壳", ""), (skirt_generator.KIND, "褶边裙子", "")])
    preset: StringProperty()

    def execute(self, context):
        obj = context.active_object
        if obj is None or live.settings_attr(obj, *_ATTRS) is None:
            self.report({'WARNING'}, "请先选中一个本插件生成的物体")
            return {'CANCELLED'}
        module = _BY_KIND[self.kind]
        if live.settings_attr(obj, module.SETTINGS) is None:
            self.report({'WARNING'}, "选中的物体不是这一类")
            return {'CANCELLED'}
        module.apply_preset(obj, self.preset)
        return {'FINISHED'}


class MESHGEN_OT_detach(Operator):
    """去掉物体上的参数。之后它是普通网格，不再随参数重建，手动编辑不会被覆盖"""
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
