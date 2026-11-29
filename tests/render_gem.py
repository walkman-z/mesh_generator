"""宝石预览渲染：默认值 + 全部预设的轴测/侧视/俯视。

输出 renders/gem_*.png。
"""

import sys
WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS); sys.path.insert(0, WS + r"\tests")
import bpy
import render_utils as u
from mesh_generator import gem_presets
u.setup()
cases = [("default", {})]
cases += [(k.lower(), dict(m['params'])) for k, m in gem_presets.PRESETS.items()]
for name, params in cases:
    u.clear_scene()
    mod, fn = "meshgen", "add_gem"
    res = getattr(getattr(bpy.ops, mod), fn)(**params)
    assert res == {'FINISHED'}, (name, res)
    obj = bpy.context.view_layer.objects.active
    obj.color = u.SKIN
    # 刻面要平光，不能平滑着色
    for p in obj.data.polygons:
        p.use_smooth = False
    u.set_solid()
    pts = u.world_points([obj])
    u.point_camera(pts, 28, -35, margin=1.10, lens=55)
    u.render(f"gem_{name}_iso.png")
    u.point_camera(pts, 5, -90, margin=1.08, lens=55)
    u.render(f"gem_{name}_front.png")
    u.point_camera(pts, 82, 0, margin=1.08, lens=55)
    u.render(f"gem_{name}_top.png")
print("DONE")
