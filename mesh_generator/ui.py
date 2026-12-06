"""UI 注册：Add > Mesh 菜单项。"""

import bpy


def menu_func(self, context):
    self.layout.separator()
    self.layout.operator("meshgen.add_shell", text="海螺/贝壳")
    self.layout.operator("meshgen.add_bow", text="蝴蝶结")
    self.layout.operator("meshgen.add_star", text="多角星")
    self.layout.operator("meshgen.add_gem", text="宝石")
    self.layout.operator("meshgen.add_fan", text="折扇")
    self.layout.operator("meshgen.add_umbrella", text="雨伞")
    self.layout.operator("meshgen.add_gear", text="齿轮")
    self.layout.operator("meshgen.add_bolt", text="螺栓")
    self.layout.operator("meshgen.add_nut", text="螺母")
    self.layout.operator("meshgen.add_button", text="纽扣")
    self.layout.operator("meshgen.add_glasses", text="眼镜")
    self.layout.operator("meshgen.add_pumpkin", text="南瓜")


def register():
    bpy.types.VIEW3D_MT_mesh_add.append(menu_func)


def unregister():
    bpy.types.VIEW3D_MT_mesh_add.remove(menu_func)
