"""渲染褶边裙子预览：线框图（对照参考图）+ 实体着色图。

用法（Git Bash，仓库根目录，先按 AGENTS.md 设置 BLENDER_USER_* 隔离变量）：
  blender --background --factory-startup --python tests/render_skirt.py

输出到 renders/skirt_*.png。线框用 Wireframe 修改器生成，Workbench 平光渲染。
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
sys.path.insert(0, WS + r"\tests")

import skirt_render_utils as u  # noqa: E402
from mesh_generator import skirt_presets  # noqa: E402


def main():
    u.setup()
    single = dict(skirt_presets.PRESETS['SINGLE']['params'])
    double = dict(skirt_presets.PRESETS['DOUBLE']['params'])
    front = lambda co: co.y < 0.0 and co.z < -0.9   # 褶边前半部分，用于特写取景

    # 1) 线框对照图：左单层（青色），右双层（灰色），构图仿参考图
    u.clear_scene()
    a = u.add_skirt(single, x=-1.25)
    b = u.add_skirt(double, x=1.35)
    wa = u.to_wireframe(a, u.CYAN, 0.0045)
    wb = u.to_wireframe(b, u.GREY, 0.0045)
    u.set_flat_dark()
    u.point_camera(u.world_points([wa, wb]), 30, -35, margin=1.06)
    u.render("skirt_wire_pair.png")

    # 2) 线框特写：单层裙的过渡带与褶边
    u.clear_scene()
    a = u.add_skirt(single)
    wa = u.to_wireframe(a, u.CYAN, 0.0045)
    u.set_flat_dark()
    u.point_camera(u.world_points([wa], front), 20, 0, margin=1.05, lens=55)
    u.render("skirt_wire_closeup.png")

    # 3) 线框俯视：看波浪的环向结构
    u.point_camera(u.world_points([wa]), 62, 0, margin=1.06)
    u.render("skirt_wire_top.png")

    # 4) 实体着色
    u.clear_scene()
    a = u.add_skirt(single)
    u.set_solid()
    u.point_camera(u.world_points([a]), 24, -40, margin=1.08)
    u.render("skirt_solid_single.png")

    u.clear_scene()
    b = u.add_skirt(double)
    u.set_solid()
    u.point_camera(u.world_points([b]), 24, -40, margin=1.08)
    u.render("skirt_solid_double.png")
    u.point_camera(u.world_points([b]), 8, 20, margin=1.08)
    u.render("skirt_solid_double_low.png")

    print("RENDER_DONE")


main()
