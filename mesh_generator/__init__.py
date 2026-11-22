"""网格生成器：Blender 5.2 参数化网格生成插件。

以参数化方式生成规律性物品的 3D 网格。
首个生成器：海螺/贝壳（对数螺线 + 生成曲线扫掠）。

菜单入口：Add > Mesh > 海螺/贝壳
"""

bl_info = {
    "name": "网格生成器 (Mesh Generator)",
    "author": "ADMIN",
    "version": (0, 1, 0),
    "blender": (5, 2, 0),
    "location": "View3D > Add > Mesh > 海螺/贝壳",
    "description": "参数化生成规律性物品网格，当前支持海螺/贝壳",
    "category": "Add Mesh",
}

import bpy

from . import shell_generator
from . import ui


def register():
    shell_generator.register()
    ui.register()


def unregister():
    ui.unregister()
    shell_generator.unregister()
