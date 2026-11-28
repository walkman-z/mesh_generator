"""调参用：把多组参数的海螺排成一行渲染成一张实体着色图，便于对比。

用法同 render_skirt.py。默认渲染 presets.py 里的全部预设；
把 USE_PRESETS 改成 False 则渲染下面 VARIANTS 里的参数（只写与默认值不同的项）。
输出 renders/shell_grid.png。
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
sys.path.insert(0, WS + r"\tests")

import render_utils as u  # noqa: E402
from mesh_generator import presets  # noqa: E402

USE_PRESETS = True

VARIANTS = [
    dict(),
    dict(cap_aperture=True),
    dict(shape='APERTURE', aperture_pinch=0.3),
    dict(growth=1.2, n_turns=8.0, ellipse_ratio=2.0, whorl_overlap=0.12, profile='SMOOTH'),
]

SPACING = 2.3     # 相邻海螺中心的最小间距
SIZE = 1.9        # 每个海螺包围盒最大边的统一尺寸
WIDTH, HEIGHT = 2400, 720


def main():
    items = ([dict(meta['params']) for meta in presets.PRESETS.values()] if USE_PRESETS
             else VARIANTS)
    u.setup()
    u.clear_scene()
    objs = []
    for i, kw in enumerate(items):
        x = (i - (len(items) - 1) / 2.0) * SPACING
        objs.append(u.add_shell(kw, x=x, size=SIZE))
    u.set_solid()
    u.point_camera(u.world_points(objs), 12, 0, margin=1.05, aspect=WIDTH / HEIGHT)
    u.render("shell_grid.png", WIDTH, HEIGHT)
    print("RENDER_DONE")


main()
