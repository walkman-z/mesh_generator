"""渲染海螺预览：默认参数、预设一览、螺口特写、鹦鹉螺俯视。

用法（Git Bash，仓库根目录，先按 AGENTS.md 设置 BLENDER_USER_* 隔离变量）：
  blender --background --factory-startup --python tests/render_preview.py

输出到 renders/shell_*.png。调参对比用 render_shell_grid.py。
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
sys.path.insert(0, WS + r"\tests")

import render_utils as u  # noqa: E402
from mesh_generator import presets  # noqa: E402


def main():
    u.setup()
    u.set_solid()

    # 1) 默认参数，四分之三视角
    u.clear_scene()
    obj = u.add_shell({})
    u.point_camera(u.world_points([obj]), 22, -40, margin=1.08)
    u.render("shell_default.png")

    # 2) 从螺口一侧近看默认参数
    u.point_camera(u.world_points([obj]), 12, 62, margin=1.08)
    u.render("shell_default_aperture.png")

    # 3) 预设一览，统一大小排成一行
    u.clear_scene()
    items = [dict(meta['params']) for meta in presets.PRESETS.values()]
    objs = []
    for i, kw in enumerate(items):
        objs.append(u.add_shell(kw, x=(i - (len(items) - 1) / 2.0) * 2.3, size=1.9))
    u.point_camera(u.world_points(objs), 12, 0, margin=1.05, aspect=2400 / 720)
    u.render("shell_presets.png", 2400, 720)

    # 4) 鹦鹉螺俯视：确认是平面对数螺线
    u.clear_scene()
    obj = u.add_shell(dict(presets.PRESETS['NAUTILUS']['params']))
    u.point_camera(u.world_points([obj]), 70, 0, margin=1.08)
    u.render("shell_nautilus_top.png")

    print("RENDER_DONE")


main()
