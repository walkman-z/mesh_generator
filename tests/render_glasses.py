"""眼镜预览渲染：默认值 + 全部预设的正面 / 轴测 / 侧视。"""
import sys
WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS); sys.path.insert(0, WS + r"\tests")
import math

import bpy
import render_utils as u
from mesh_generator import glasses_presets
u.setup()
cases = [("default", {})]
cases += [(k.lower(), dict(m['params'])) for k, m in glasses_presets.PRESETS.items()]
for name, params in cases:
    u.clear_scene()
    assert bpy.ops.meshgen.add_glasses(**params) == {'FINISHED'}
    obj = bpy.context.view_layer.objects.active
    obj.color = u.SKIN
    # 镜框在 XY 平面（正面朝 +Z）。绕 X 轴旋转 80° 把它立起来，
    # 就成了“戴在脸上”的姿态：正面朝向相机（−Y 方向）。
    obj.rotation_euler = (math.radians(80.0), 0.0, 0.0)
    u.set_solid()
    pts = u.world_points([obj])
    u.point_camera(pts, 5, 0, margin=1.12, lens=55)
    u.render(f"gls_{name}_front.png")
    u.point_camera(pts, 28, -40, margin=1.15, lens=55)
    u.render(f"gls_{name}_iso.png")
    u.point_camera(pts, 5, -85, margin=1.12, lens=55)
    u.render(f"gls_{name}_side.png")
print("DONE")
