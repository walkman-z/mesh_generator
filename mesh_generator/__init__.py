"""网格生成器：Blender 5.2 参数化网格生成插件。

以参数化方式生成规律性物品的 3D 网格。
生成器：
  * 海螺/贝壳（对数螺线 + 生成曲线扫掠）
  * 蝴蝶结（缎带环 + 中心结 + 垂带）
  * 多角星（星形轮廓挤出 + 倒角）
  * 宝石（冠部 + 腰部 + 亭部的刻面切割）
  * 折扇（折裥扇面 + 扇骨）
  * 雨伞（拱形伞面 + 伞尖 + 伞柄 + 骨架）
  * 齿轮（渐开线齿廓 + 中心孔 + 轮毂）
  * 螺栓（六角头 + 螺纹杆）
  * 螺母（六角外形 + 中心孔 + 倒角）
  * 纽扣（圆片 + 边缘圆角 + 正面凹陷 + 孔）
  * 眼镜（镜框 + 镜片 + 鼻梁 + 镜腿）
  * 南瓜（瓣状球体 + 顶部凹陷 + 瓜蒂）

编辑模式工具：
  * 波浪化边：把选中一排顶点推成波浪，正弦或方形波形（不改拓扑）

入口：
  * 添加菜单：View3D > Add > Mesh，每次新建一个物体，F9 面板可调参数；
  * N 面板：3D 视图侧栏 > 网格生成器，新建，或对选中的物体实时调参。
"""

bl_info = {
    "name": "网格生成器 (Mesh Generator)",
    "author": "ADMIN",
    "version": (0, 19, 0),
    "blender": (5, 2, 0),
    "location": "View3D > Add > Mesh；N 面板 > 网格生成器",
    "description": "参数化生成规律性物品网格：海螺/贝壳、蝴蝶结、多角星、宝石、折扇、雨伞、齿轮、螺栓、螺母、纽扣、眼镜、南瓜",
    "category": "Add Mesh",
}

import bpy

from . import shell_generator
from . import bow_generator
from . import star_generator
from . import gem_generator
from . import wave_generator
from . import fan_generator
from . import umbrella_generator
from . import gear_generator
from . import bolt_generator
from . import nut_generator
from . import button_generator
from . import glasses_generator
from . import pumpkin_generator
from . import hotreload
from . import panels
from . import ui


def register():
    shell_generator.register()
    bow_generator.register()
    star_generator.register()
    gem_generator.register()
    wave_generator.register()
    fan_generator.register()
    umbrella_generator.register()
    gear_generator.register()
    bolt_generator.register()
    nut_generator.register()
    button_generator.register()
    glasses_generator.register()
    pumpkin_generator.register()
    hotreload.register()
    panels.register()
    ui.register()


def unregister():
    ui.unregister()
    panels.unregister()
    hotreload.unregister()
    pumpkin_generator.unregister()
    glasses_generator.unregister()
    button_generator.unregister()
    nut_generator.unregister()
    bolt_generator.unregister()
    gear_generator.unregister()
    umbrella_generator.unregister()
    fan_generator.unregister()
    wave_generator.unregister()
    gem_generator.unregister()
    star_generator.unregister()
    bow_generator.unregister()
    shell_generator.unregister()
