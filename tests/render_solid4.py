"""齿轮 / 螺栓 / 螺母 / 纽扣的预览渲染：默认值 + 全部预设。"""
import sys
WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS); sys.path.insert(0, WS + r"\tests")
import bpy
import render_utils as u
from mesh_generator import (bolt_presets, button_presets, gear_presets,
                            nut_presets)
u.setup()
CASES = (
    ("gear", "add_gear", gear_presets, [(35, -35), (88, -20)]),
    ("bolt", "add_bolt", bolt_presets, [(25, -35), (5, -90)]),
    ("nut", "add_nut", nut_presets, [(35, -35), (80, -20)]),
    ("btn", "add_button", button_presets, [(35, -35), (75, -20)]),
)
for prefix, opname, presets, views in CASES:
    cases = [("default", {})]
    cases += [(k.lower(), dict(m['params'])) for k, m in presets.PRESETS.items()]
    for name, params in cases:
        u.clear_scene()
        assert getattr(bpy.ops.meshgen, opname)(**params) == {'FINISHED'}
        obj = bpy.context.view_layer.objects.active
        obj.color = u.SKIN
        u.set_solid()
        pts = u.world_points([obj])
        for i, (el, az) in enumerate(views):
            u.point_camera(pts, el, az, margin=1.15, lens=50)
            u.render(f"s4_{prefix}_{name}_{i}.png")
print("DONE")
