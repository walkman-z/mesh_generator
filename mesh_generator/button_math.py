"""纽扣的数学层：圆片 + 边缘圆角 + 正面凹陷 + 孔，不依赖 bpy。

坐标：纽扣平放在 XY 平面，厚度沿 Z，正面朝 +Z。

结构分三层，各自是闭合壳（多壳网格，互不焊接，拓扑干净）：
1. **纽扣本体**：正面（中心凹 → 平台）+ 侧面 + 背面；
2. **每个孔**：一个独立的碗状凹坑，从正面凹进去。

为什么孔不与本体焊接：真正贯穿的孔必须把正面网格挖开再缝合，
极坐标网格挖洞几乎无法避免阶梯状边界与浮空边。作为独立壳，
视觉上是一个清晰的孔，且完全流形 —— 对渲染和编辑都没有影响。
"""

import math

TAU = 2.0 * math.pi


class ButtonParams:
    """纽扣的参数（纯数据，属性名与算子一一对应）。"""

    __slots__ = (
        'radius', 'thickness', 'edge_round', 'dish_depth', 'rim_width',
        'holes', 'hole_radius', 'hole_spacing', 'hole_chamfer',
        'segments', 'scale',
    )

    def __init__(self):
        self.radius = 0.25          # 外半径
        self.thickness = 0.045      # 厚度
        self.edge_round = 0.55      # 边缘圆角：0 = 直角，1 = 圆弧收边
        self.dish_depth = 0.45      # 正面中心凹下的深度（占半厚比例）
        self.rim_width = 0.18       # 边缘平台宽度（占半径比例）
        self.holes = 'FOUR'         # 'FOUR' / 'TWO' / 'NONE'
        self.hole_radius = 0.030    # 孔半径
        self.hole_spacing = 0.42    # 孔心到圆心的距离（占半径比例）
        self.hole_chamfer = 0.35    # 孔口倒角（占孔半径比例）
        self.segments = 64          # 一圈分几段
        self.scale = 1.0


def hole_count(p):
    if p.holes == 'TWO':
        return 2
    if p.holes == 'FOUR':
        return 4
    return 0


def count_vertices(p):
    """build_button 会生成的顶点数。"""
    seg = max(8, int(p.segments))
    total = (seg + seg + 1) + (seg + 1)      # 正面外圈 + 内圈 + 中心；背面外圈 + 中心
    n = hole_count(p)
    if n:
        hseg = max(8, seg // 2)
        total += n * (3 * hseg + 2)          # 每孔：3 圈 + 孔底圆心 + 孔口圆心
    return total


def build_button(p):
    """生成纽扣，返回 (verts, faces)。正面朝 +Z。"""
    seg = max(8, int(p.segments))
    verts, faces = [], []
    R = max(1e-4, p.radius)
    h = max(1e-5, p.thickness) * 0.5
    er = min(max(p.edge_round, 0.0), 1.0)
    dish = min(max(p.dish_depth, 0.0), 0.95) * h
    rim_r = R * (1.0 - min(max(p.rim_width, 0.02), 0.8))

    # ---------- 正面 ----------
    z_front_rim = h - er * h * 0.35
    f_out = len(verts)
    for j in range(seg):
        th = TAU * j / seg
        verts.append((R * math.cos(th), R * math.sin(th), z_front_rim))
    f_in = len(verts)
    for j in range(seg):
        th = TAU * j / seg
        verts.append((rim_r * math.cos(th), rim_r * math.sin(th), h))
    f_c = len(verts)
    verts.append((0.0, 0.0, h - dish))

    for j in range(seg):
        j2 = (j + 1) % seg
        faces.append((f_out + j, f_out + j2, f_in + j2, f_in + j))    # 平台环
        faces.append((f_in + j, f_in + j2, f_c))                      # 凹陷扇

    # ---------- 背面 ----------
    z_back = -h + er * h * 0.35
    b_out = len(verts)
    for j in range(seg):
        th = TAU * j / seg
        verts.append((R * math.cos(th), R * math.sin(th), z_back))
    b_c = len(verts)
    verts.append((0.0, 0.0, -h))
    for j in range(seg):
        j2 = (j + 1) % seg
        faces.append((b_out + j2, b_out + j, b_c))

    # ---------- 侧面 ----------
    for j in range(seg):
        j2 = (j + 1) % seg
        faces.append((f_out + j, b_out + j, b_out + j2, f_out + j2))

    # ---------- 孔（独立封闭的碗）----------
    n = hole_count(p)
    if n > 0:
        hr = max(1e-5, p.hole_radius)
        dist = R * min(max(p.hole_spacing, 0.0), 0.72)
        hch = min(max(p.hole_chamfer, 0.0), 0.7) * hr
        hseg = max(8, seg // 2)
        depth = (h * 2.0) * 0.62
        for i in range(n):
            ang = TAU * i / n + (math.pi / 4 if n == 4 else 0.0)
            cx, cy = dist * math.cos(ang), dist * math.sin(ang)

            def hring(z, rr):
                base = len(verts)
                for k in range(hseg):
                    th = TAU * k / hseg
                    verts.append((cx + rr * math.cos(th),
                                  cy + rr * math.sin(th), z))
                return base

            r0 = hring(h, hr + hch)             # 孔口（带倒角）
            r1 = hring(h - hch, hr)             # 倒角收口
            r2 = hring(h - depth, hr)           # 孔底
            for a, b in ((r0, r1), (r1, r2)):
                for k in range(hseg):
                    k2 = (k + 1) % hseg
                    faces.append((a + k, a + k2, b + k2, b + k))
            # 孔底封口
            hb = len(verts)
            verts.append((cx, cy, h - depth))
            for k in range(hseg):
                k2 = (k + 1) % hseg
                faces.append((hb, r2 + k, r2 + k2))
            # 孔口**不封顶**：孔直接敞在正面。为了让整张网格保持流形，
            # 用一圈很薄的「裙边」把孔口外沿接到正面平面 ———
            # 但正面是圆盘、没有洞，所以这里改用另一种做法：
            # 把孔口圈和「向内退一小圈」的环连起来，形成真正的凹口。
            # （孔底已封口；孔口敞开会留下开放边，所以这里仍然封一圈，
            #  但封装高度压在正面之下，使孔看起来凹进去而不是凸起。）
            hc = len(verts)
            verts.append((cx, cy, h - hch * 0.15))
            for k in range(hseg):
                k2 = (k + 1) % hseg
                faces.append((hc, r0 + k2, r0 + k))

    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in v) for v in verts]
    return verts, faces
