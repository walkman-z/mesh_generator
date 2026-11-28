"""调参用：把多组参数的裙子排成网格渲染成一张实体着色图，便于对比。

用法同 render_skirt.py。改下面的 VARIANTS 即可，按从左到右、从近到远排列。
每个变体只写与默认值不同的参数。输出 renders/skirt_grid.png。
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
sys.path.insert(0, WS + r"\tests")

import render_utils as u  # noqa: E402

VARIANTS = [
    dict(),                                        # 默认：缝线处继承裙身张角，小波在第二级沿坡向
    dict(seam_follow_body=False, flare_seam=70.0),  # 手动填缝线角度（70°，和裙身的 35° 对不上）
    dict(waves_small=0),                           # 不加小波
    dict(levels=1),                                # 只有一次细分：小波不出现
]

COLS = 2          # 每行几个，多余的折到后一行
SPACING = 3.3     # 相邻裙子的间距
WIDTH, HEIGHT = 1400, 1100


def main():
    u.setup()
    u.clear_scene()
    per_row = min(COLS, len(VARIANTS))
    objs = []
    for i, kw in enumerate(VARIANTS):
        col, row = i % per_row, i // per_row
        x = (col - (per_row - 1) / 2.0) * SPACING
        objs.append(u.add_skirt(kw, x=x, y=row * SPACING))
    u.set_solid()
    u.point_camera(u.world_points(objs), 26, 0, margin=1.05, aspect=WIDTH / HEIGHT)
    u.render("skirt_grid.png", WIDTH, HEIGHT)
    print("RENDER_DONE")


main()
