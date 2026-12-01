"""折扇与雨伞预览渲染：默认值 + 全部预设的轴测/侧视/俯视。

输出 renders/fan_*.png、renders/umb_*.png。
"""

import sys
WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS); sys.path.insert(0, WS + r"\tests")
import bpy
import render_utils as u
from mesh_generator import fan_presets, umbrella_presets
u.setup()

CASES = (
    ("fan", "add_fan", fan_presets, "fan"),
    ("umb", "add_umbrella", umbrella_presets, "umb"),
)

for prefix, opname, presets, _ in CASES:
    cases = [("default", {})]
    cases += [(k.lower(), dict(m['params'])) for k, m in presets.PRESETS.items()]
    for name, params in cases:
        u.clear_scene()
        res = getattr(bpy.ops.meshgen, opname)(**params)
        assert res == {'FINISHED'}, (name, res)
        obj = bpy.context.view_layer.objects.active
        obj.color = u.SKIN
        u.set_solid()
        pts = u.world_points([obj])
        u.point_camera(pts, 28, -35, margin=1.12, lens=55)
        u.render(f"{prefix}_{name}_iso.png")
        u.point_camera(pts, 8, -90, margin=1.10, lens=55)
        u.render(f"{prefix}_{name}_front.png")
        u.point_camera(pts, 84, 0, margin=1.10, lens=55)
        u.render(f"{prefix}_{name}_top.png")
print("DONE")
