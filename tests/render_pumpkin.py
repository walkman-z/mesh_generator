"""南瓜预览渲染：默认值 + 全部预设的轴测 / 正面 / 俯视。"""
import sys
WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS); sys.path.insert(0, WS + r"\tests")
import bpy
import render_utils as u
from mesh_generator import pumpkin_presets
u.setup()
cases = [("default", {})]
cases += [(k.lower(), dict(m['params'])) for k, m in pumpkin_presets.PRESETS.items()]
for name, params in cases:
    u.clear_scene()
    assert bpy.ops.meshgen.add_pumpkin(**params) == {'FINISHED'}
    obj = bpy.context.view_layer.objects.active
    obj.color = u.SKIN
    u.set_solid()
    pts = u.world_points([obj])
    u.point_camera(pts, 15, -55, margin=1.12, lens=55)
    u.render(f"pkm_{name}_iso.png")
    u.point_camera(pts, 4, -90, margin=1.10, lens=55)
    u.render(f"pkm_{name}_front.png")
    u.point_camera(pts, 78, -30, margin=1.10, lens=55)
    u.render(f"pkm_{name}_top.png")
print("DONE")
