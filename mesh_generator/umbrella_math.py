"""雨伞的数学层：伞面（带伞骨起伏）+ 伞柄 + 伞尖 + 骨架，不依赖 bpy。

伞面的几何：
- 伞面是一个**旋转曲面**：从中心（伞顶）向下、向外展开到伞缘；
- 母线是一条圆弧（由 canopy_height 与 canopy_radius 决定），
  所以伞面是饱满的拱形而不是圆锥；
- **伞骨起伏**：沿环向每隔一段（每根伞骨之间）伞面向内凹一点，
  所以伞缘呈波浪状、伞面有起伏的棱线——这是真实雨伞的样子；
- 伞面有厚度（双层），这样从下面看也是实体。

其他部件：
- **伞尖**：顶部的细锥；
- **伞柄**：从伞面中心向下的一根圆柱，末端可加弯钩；
- **骨架**：从伞顶沿伞面延伸到伞缘的细条（可选）。

坐标：伞顶在 z=0，伞面向下、向外展开（z 为负）；伞柄沿 -Z 延伸。
"""

import math
from math import sin, cos, pi, radians


class UmbrellaParams:
    """雨伞的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'canopy_radius', 'canopy_height', 'ribs', 'scallop', 'sag',
        'canopy_thickness',
        'shaft_radius', 'shaft_length', 'hook',
        'tip_length', 'show_tip',
        'show_ribs', 'rib_width',
        'segments_per_rib', 'rows',
        'scale',
    )

    def __init__(self):
        self.canopy_radius = 1.0    # 伞面半径
        self.canopy_height = 0.45   # 伞面高度（伞顶到伞缘的垂直落差）
        self.ribs = 8               # 伞骨数（伞面的棱线数）
        self.scallop = 0.5          # 伞缘的凹陷程度：0 = 圆形伞缘，1 = 深波浪
        self.sag = 0.35             # 伞面在伞骨之间的下垂量（0..1）
        self.canopy_thickness = 0.012  # 伞面厚度

        self.shaft_radius = 0.022   # 伞柄半径
        self.shaft_length = 1.5     # 伞柄长度（从伞顶往下）
        self.hook = 0.0             # 末端弯钩的半径；0 = 直柄

        self.tip_length = 0.16      # 伞尖长度
        self.show_tip = True        # 是否做伞尖

        self.show_ribs = False      # 是否做骨架（细条）
        self.rib_width = 0.012      # 骨架宽度

        self.segments_per_rib = 6   # 每根伞骨之间沿环向的细分
        self.rows = 8               # 沿伞面母线的行数

        self.scale = 1.0


def _canopy_profile(t, p):
    """伞面母线上的点：t=0 伞顶、t=1 伞缘。返回 (半径, z)。

    母线是圆弧：`r = R·sin(t·π/2)`、`z = -H·(1-cos(t·π/2))`，
    这样顶部平缓、边缘陡，和真实伞面的拱形接近。
    """
    # 顶部留一点半径：r=0 会让整圈顶点重合，产生一堆零面积面。
    a = t * pi * 0.5
    r = p.canopy_radius * 0.045 + (p.canopy_radius - p.canopy_radius * 0.045) * sin(a)
    z = -p.canopy_height * (1.0 - cos(a))
    return r, z


def canopy_point(u, t, p):
    """伞面上环向参数 u（0..1，一圈）、母线参数 t（0..1）。

    返回 (点, 外法向)。伞骨处的伞面不凹，骨与骨之间向内凹（sag）。
    """
    n = max(3, int(p.ribs))
    # 环向相位：每根伞骨一个周期
    ang = 2.0 * pi * u
    # 相邻伞骨之间的相对位置（0 = 在伞骨上，0.5 = 两根之间）
    phase = (u * n) % 1.0
    mid = 2.0 * (phase if phase <= 0.5 else 1.0 - phase)   # 0..1，骨间最大 1

    r0, z0 = _canopy_profile(t, p)
    # 伞骨之间向内凹：半径缩小 + 高度下沉，随 t 增大（越靠伞缘越明显）
    sag = min(max(p.sag, 0.0), 1.0)
    k = sag * (mid ** 1.5) * (t ** 1.2)
    r = r0 * (1.0 - 0.06 * k)
    z = z0 - p.canopy_height * 0.10 * k

    # 伞缘波浪：只在最外缘（t 接近 1）显著
    if t > 0.8:
        w = (t - 0.8) / 0.2
        r -= p.canopy_radius * 0.05 * min(max(p.scallop, 0.0), 1.0) * mid * w
        z -= p.canopy_height * 0.06 * min(max(p.scallop, 0.0), 1.0) * mid * w

    return (r * cos(ang), r * sin(ang), z), (r0, z0)


def canopy_normal(u, t, p):
    """伞面在 (u, t) 处的**朝外**单位法向。

    曲面是旋转面，所以先在母线平面里算法向，再绕轴转到 3D：
    母线切向 T = (dr, dz)，朝外法向取 (-dz, dr)。
    顶部 T 是水平的、法向朝上；伞缘 T 竖直向下、法向水平朝外 —— 符合直觉。
    """
    h = 1e-4
    t0 = max(0.0, t - h)
    t1 = min(1.0, t + h)
    r0, z0 = _canopy_profile(t0, p)
    r1, z1 = _canopy_profile(t1, p)
    dr, dz = r1 - r0, z1 - z0
    nr, nz = -dz, dr
    length = math.hypot(nr, nz) or 1.0
    nr, nz = nr / length, nz / length
    ang = 2.0 * pi * u
    return (nr * cos(ang), nr * sin(ang), nz)


def count_vertices(p):
    """build_umbrella 会生成的顶点数，用来在实时重建前拦住过高的细分。"""
    n = max(3, int(p.ribs))
    spr = max(2, int(p.segments_per_rib))
    rows = max(2, int(p.rows))
    ring = n * spr                      # 一圈的顶点数
    # 伞面：上下两层 × (rows+1) 行 × ring，再各补一个顶点中心
    canopy = 2 * (rows + 1) * ring + 2
    total = canopy
    if p.show_tip:
        total += 2 * ring               # 伞尖：两圈
        total += 1                      # 尖端一点
        total += 1                      # 底部封口中心点
    # 伞柄：sides × 2 圈（顶部与底部）+ 底盖
    SIDES = 8
    total += 2 * SIDES + 2          # 两圈 + 上下两个封口中心
    if p.hook > 1e-9:
        total += 4 * SIDES              # 弯钩：segs+1 = 4 圈
    if p.show_ribs:
        total += n * 4 * (rows + 1)     # 每根骨架 4 排（上、下各两条）× (rows+1)
    return total


def build_umbrella(p):
    """生成雨伞，返回 (verts, faces)。

    伞顶在 z=0，伞面向下展开（z<0），伞柄沿 -Z 延伸。
    """
    n = max(3, int(p.ribs))
    spr = max(2, int(p.segments_per_rib))
    rows = max(2, int(p.rows))
    ring = n * spr
    thick = max(1e-5, p.canopy_thickness)

    verts, faces = [], []

    # ---------- 伞面：上下两层 ----------
    layer_bases = []
    for zoff in (thick * 0.5, -thick * 0.5):
        base = len(verts)
        for ri in range(rows + 1):
            t = ri / rows
            for k in range(ring):
                u = k / ring
                (x, y, z), _ = canopy_point(u, t, p)
                verts.append((x, y, z + zoff))
        layer_bases.append(base)
    top_base, bot_base = layer_bases

    m = ring
    # 顶面与底面（各自闭合，绕向相反）
    for ri in range(rows):
        for k in range(m):
            k2 = (k + 1) % m
            a = top_base + ri * m + k
            b = top_base + ri * m + k2
            c = top_base + (ri + 1) * m + k2
            d = top_base + (ri + 1) * m + k
            faces.append((a, b, c, d))
            # 底面反向
            a, b, c, d = (bot_base + ri * m + k, bot_base + (ri + 1) * m + k,
                          bot_base + (ri + 1) * m + k2, bot_base + ri * m + k2)
            faces.append((a, b, c, d))

    # 伞顶处两层要封口（t=0 那一圈的 r=0，顶点重合，直接跳过）与伞缘封边
    # 伞缘（ri=rows）：上下两层的最后一行之间
    for k in range(m):
        k2 = (k + 1) % m
        t0 = top_base + rows * m + k
        t1 = top_base + rows * m + k2
        b0 = bot_base + rows * m + k
        b1 = bot_base + rows * m + k2
        # 侧壁：顶面那一行走的边是 t1→t0（d→a），底面是 b0→b1。
        # 侧壁要同时与两者相反，所以顺序是 t0→t1→b1→b0。
        faces.append((t0, t1, b1, b0))
    # 伞顶（t=0）那一圈已有小半径，直接封一个圆盘（上下各一个扇形）
    top_c = len(verts)
    verts.append((0.0, 0.0, thick * 0.5))
    bot_c = len(verts)
    verts.append((0.0, 0.0, -thick * 0.5))
    for k in range(m):
        k2 = (k + 1) % m
        faces.append((top_c, top_base + k2, top_base + k))
        faces.append((bot_c, bot_base + k, bot_base + k2))

    # ---------- 伞尖 ----------
    if p.show_tip:
        tl = p.tip_length
        b0 = len(verts)
        # 一圈在 z=0（伞顶），另一圈在 z=+tl*0.35（略粗），再收到尖端
        for k in range(ring):
            u = k / ring
            r = 0.012
            verts.append((r * cos(2 * pi * u), r * sin(2 * pi * u), 0.005))
        b1 = len(verts)
        for k in range(ring):
            u = k / ring
            r = 0.008
            verts.append((r * cos(2 * pi * u), r * sin(2 * pi * u), tl * 0.45))
        tip = len(verts)
        verts.append((0.0, 0.0, tl))
        for k in range(ring):
            k2 = (k + 1) % ring
            faces.append((b0 + k, b0 + k2, b1 + k2, b1 + k))
            faces.append((tip, b1 + k, b1 + k2))
        # 伞尖底部封口：扇形封到中心点
        tip_base_c = len(verts)
        verts.append((0.0, 0.0, 0.005))
        for k in range(ring):
            k2 = (k + 1) % ring
            faces.append((tip_base_c, b0 + k2, b0 + k))

    # ---------- 伞柄 ----------
    SIDES = 8
    sr = p.shaft_radius
    z_top = -0.01
    z_bot = -p.shaft_length
    b0 = len(verts)
    for z in (z_top, z_bot):
        for k in range(SIDES):
            a = 2 * pi * k / SIDES
            verts.append((sr * cos(a), sr * sin(a), z))
    for k in range(SIDES):
        k2 = (k + 1) % SIDES
        faces.append((b0 + k, b0 + k2, b0 + SIDES + k2, b0 + SIDES + k))
    # 上下端封口
    c_top = len(verts)
    verts.append((0.0, 0.0, z_top))
    for k in range(SIDES):
        k2 = (k + 1) % SIDES
        faces.append((c_top, b0 + k2, b0 + k))
    c_bot = len(verts)
    verts.append((0.0, 0.0, z_bot))
    for k in range(SIDES):
        k2 = (k + 1) % SIDES
        faces.append((c_bot, b0 + SIDES + k, b0 + SIDES + k2))

    # ---------- 弯钩 ----------
    if p.hook > 1e-9:
        hr = p.hook
        segs = 3
        prev = len(verts) - 1
        # 沿半圆弯过去
        prev_base = None
        for si in range(segs + 1):
            a = pi * si / segs
            cx = hr * (1 - cos(a))
            cz = z_bot - hr * sin(a)
            base = len(verts)
            for k in range(SIDES):
                th = 2 * pi * k / SIDES
                verts.append((cx + sr * cos(th) * 0.9,
                              sr * sin(th) * 0.9,
                              cz))
            if prev_base is not None:
                for k in range(SIDES):
                    k2 = (k + 1) % SIDES
                    faces.append((prev_base + k, prev_base + k2,
                                  base + k2, base + k))
            prev_base = base

    # ---------- 骨架 ----------
    # 骨架在伞面**下方**（真实雨伞的伞骨就托在伞面下面），
    # 每条是一根有矩形截面的细条：沿母线的每排有 4 个顶点
    # （截面四角，按固定的循环顺序），四边形带顺着这个顺序铺。
    if p.show_ribs:
        hw = max(1e-4, p.rib_width * 0.5)     # 半宽
        depth = max(1e-4, p.rib_width)        # 条子厚度
        gap = 0.001                           # 与伞面之间的缝隙，避免共面闪烁
        for k in range(n):
            u = k / n
            ang = 2.0 * pi * u
            tx, ty = -sin(ang), cos(ang)       # 环向切向
            base = len(verts)
            for ri in range(rows + 1):
                t = ri / rows
                (cx, cy, cz), _ = canopy_point(u, t, p)
                nx, ny, nz = canopy_normal(u, t, p)
                # 伞面底面：从母线点沿法向往里退半个伞面厚度
                bx = cx - nx * (thick * 0.5)
                by = cy - ny * (thick * 0.5)
                bz = cz - nz * (thick * 0.5)
                near = gap                        # 上表面，贴近伞面
                far = gap - depth                 # 下表面，往伞内侧
                # 截面四角，固定的循环顺序：
                # 0 = 上右、1 = 上左、2 = 下左、3 = 下右
                for sign, push in ((1.0, near), (-1.0, near),
                                   (-1.0, far), (1.0, far)):
                    verts.append((bx + sign * hw * tx + nx * push,
                                  by + sign * hw * ty + ny * push,
                                  bz + nz * push))

            def ring(ri, c):
                return base + ri * 4 + c

            # 四边形带：每段按截面循环顺序连一圈
            for ri in range(rows):
                for c in range(4):
                    c2 = (c + 1) % 4
                    faces.append((ring(ri, c), ring(ri, c2),
                                  ring(ri + 1, c2), ring(ri + 1, c)))
            # 两端封口：与相邻那圈四边形带的方向相反
            faces.append((ring(0, 0), ring(0, 3), ring(0, 2), ring(0, 1)))
            faces.append((ring(rows, 0), ring(rows, 1),
                          ring(rows, 2), ring(rows, 3)))


    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in v) for v in verts]
    return verts, faces
