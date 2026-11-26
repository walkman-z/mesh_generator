"""网格生成器：Blender 5.2 参数化网格生成插件。

以参数化方式生成规律性物品的 3D 网格。
生成器：
  * 海螺/贝壳（对数螺线 + 生成曲线扫掠）
  * 褶边裙子（固定段数裙身 + 逐级细分、周期偏移的褶边）

菜单入口：View3D > Add > Mesh
"""

bl_info = {
    "name": "网格生成器 (Mesh Generator)",
    "author": "ADMIN",
    "version": (0, 2, 0),
    "blender": (5, 2, 0),
    "location": "View3D > Add > Mesh",
    "description": "参数化生成规律性物品网格：海螺/贝壳、褶边裙子",
    "category": "Add Mesh",
}

import bpy

from . import shell_generator
from . import skirt_generator
from . import ui


def register():
    shell_generator.register()
    skirt_generator.register()
    ui.register()


def unregister():
    ui.unregister()
    skirt_generator.unregister()
    shell_generator.unregister()
