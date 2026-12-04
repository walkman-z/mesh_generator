"""眼镜的数学层：两个镜框 + 鼻梁 + 两条镜腿，不依赖 bpy。

坐标：镜框在 XY 平面内（正面朝 +Z），镜腿沿 −Y 向后伸展。
原点在两镜片之间、镜框高度的中点。

结构：
- **镜框**：一个有机形状的闭合环（圆形 / 椭圆 / 圆角方），
  沿轮廓扫掠一个有厚度的矩形截面；
- **镜片**：可选，把镜框内圈封起来（薄片）；
- **鼻梁**：连接两个内框的短桥；
- **镜腿**：从外框向后延伸，末端向下折（挂在耳朵上）。
"""

import math

from . import solid_math

TAU = 2.0 * math.pi


class GlassesParams:
    """眼镜的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'lens_radius', 'lens_width', 'lens_height', 'bridge_gap',
        'rim_thickness', 'rim_width', 'lens_shape',
        'with_lenses', 'lens_thickness',
        'bridge_width', 'bridge_lift',
        'temple_length', 'temple_drop', 'temple_thickness',
        'rim_segments', 'scale',
    )

    def __init__(self):
        self.lens_radius = 0.30       # 镜片半径（圆形时是半径，其它形状是基准尺寸）
        self.lens_width = 1.0         # 横向拉伸（椭圆 / 圆角方用）
        self.lens_height = 1.0        # 纵向拉伸
        self.lens_shape = 'ROUND'     # 'ROUND' / 'OVAL' / 'SQUARE'
        self.bridge_gap = 0.10        # 两镜框内侧的水平间距

        self.rim_thickness = 0.028    # 镜框沿视线方向的厚度（Z）
        self.rim_width = 0.030        # 镜框的径向宽度

        self.with_lenses = True       # 是否生成镜片
        self.lens_thickness = 0.010   # 镜片厚度

        self.bridge_width = 0.026     # 鼻梁的截面宽度
        self.bridge_lift = 0.0        # 鼻梁相对镜框中心的抬高

        self.temple_length = 1.15     # 镜腿长度（沿 −Y）
        self.temple_drop = 0.30       # 镜腿末端的下垂
        self.temple_thickness = 0.022  # 镜腿截面尺寸

        self.rim_segments = 48        # 镜框一圈的分段数
        self.scale = 1.0


def _lens_outline(p, n):
    """镜片轮廓（单位圆以内的点），返回 [(x, y)]，按逆时针。"""
    pts = []
    for i in range(n):
        a = TAU * i / n
        ca, sa = math.cos(a), math.sin(a)
        if p.lens_shape == 'SQUARE':
            # 圆角方形：超椭圆 |x|^n + |y|^n = 1
            e = 4.0
            denom = (abs(ca) ** e + abs(sa) ** e) ** (1.0 / e)
            ca, sa = ca / max(denom, 1e-9), sa / max(denom, 1e-9)
        elif p.lens_shape == 'OVAL':
            pass                       # 靠 lens_width/height 拉伸
        pts.append((ca, sa))
    return pts


def _lens_center(p, side):
    """左（-1）或右（+1）镜片的中心 X。

    镜片宽度 = 2 × lens_radius × lens_width，
    两镜片内侧相距 bridge_gap，所以中心距 = 镜片宽 + 间距。
    """
    half_w = p.lens_radius * p.lens_width
    return side * (half_w + p.bridge_gap * 0.5)


def count_vertices(p):
    """build_glasses 会生成的顶点数。"""
    seg = max(12, int(p.rim_segments))
    total = 0
    # 每个镜框：沿轮廓 seg 个站，每站 4 个截面角点（矩形截面）
    total += 2 * seg * 4
    if p.with_lenses:
        # 每个镜片：内外两圈 + 中心（两面各一个中心）
        total += 2 * (seg * 2 + 2)
    # 鼻梁：3 站 × 4 角 + 两端封口各 1 个中心
    total += 3 * 4 + 2
    # 镜腿：每条 3 站 × 4 角 + 两端封口各 1 个中心
    total += 2 * (3 * 4 + 2)
    return total


def build_glasses(p):
    """生成眼镜，返回 (verts, faces)。镜框在 XY 平面，镜腿向 −Y。"""
    seg = max(12, int(p.rim_segments))
    verts, faces = [], []
    outline = _lens_outline(p, seg)

    rw = max(1e-4, p.rim_width)
    rt = max(1e-4, p.rim_thickness)
    profile = solid_math.rect_profile(rt * 0.5, rw * 0.5)

    for side in (-1, 1):
        cx = _lens_center(p, side)
        half_w = p.lens_radius * p.lens_width
        half_h = p.lens_radius * p.lens_height
        # 镜框中心线：轮廓放大到“镜片边缘 + 半个框宽”
        path = []
        for (ux, uy) in outline:
            x = cx + ux * (half_w + rw * 0.5)
            y = uy * (half_h + rw * 0.5)
            path.append((x, y, 0.0))
        v, f = solid_math.sweep_profile(path, profile, closed=True)
        base = len(verts)
        verts += v
        faces += [tuple(i + base for i in fc) for fc in f]

        # 镜片：填充镜框内圈
        if p.with_lenses:
            lt = max(1e-5, p.lens_thickness) * 0.5
            inner = []
            for (ux, uy) in outline:
                inner.append((cx + ux * half_w, uy * half_h, 0.0))
            # 上下两面
            top_b = len(verts)
            for (x, y, _z) in inner:
                verts.append((x, y, lt))
            bot_b = len(verts)
            for (x, y, _z) in inner:
                verts.append((x, y, -lt))
            ct = len(verts)
            verts.append((cx, 0.0, lt))
            cb = len(verts)
            verts.append((cx, 0.0, -lt))
            for k in range(seg):
                k2 = (k + 1) % seg
                faces.append((ct, top_b + k, top_b + k2))
                faces.append((cb, bot_b + k2, bot_b + k))
            # 镜片侧边
            for k in range(seg):
                k2 = (k + 1) % seg
                faces.append((top_b + k, bot_b + k, bot_b + k2, top_b + k2))

    # ---------- 鼻梁 ----------
    bw = max(1e-4, p.bridge_width)
    left = _lens_center(p, -1) + p.lens_radius * p.lens_width
    right = _lens_center(p, 1) - p.lens_radius * p.lens_width
    y_bridge = p.bridge_lift
    path = [(left, y_bridge, 0.0), ((left + right) * 0.5, y_bridge + bw * 0.35, 0.0),
            (right, y_bridge, 0.0)]
    prof = solid_math.rect_profile(bw * 0.5, max(1e-4, p.rim_thickness) * 0.5)
    v, f = solid_math.sweep_profile(path, prof, cap=True)
    base = len(verts)
    verts += v
    faces += [tuple(i + base for i in fc) for fc in f]

    # ---------- 镜腿 ----------
    tt = max(1e-4, p.temple_thickness)
    prof = solid_math.rect_profile(tt * 0.25, tt * 0.5)
    half_h = p.lens_radius * p.lens_height
    for side in (-1, 1):
        cx = _lens_center(p, side) + side * p.lens_radius * p.lens_width
        y0 = 0.0
        y1 = -p.temple_length * 0.55
        y2 = -p.temple_length
        # 从镜框外侧向后，末端向下折
        path = [
            (cx, y0, 0.0),
            (cx + side * 0.01, y1, 0.0),
            (cx + side * 0.02, y2, -p.temple_drop),
        ]
        v, f = solid_math.sweep_profile(path, prof, cap=True)
        base = len(verts)
        verts += v
        faces += [tuple(i + base for i in fc) for fc in f]

    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in vv) for vv in verts]
    return verts, faces
