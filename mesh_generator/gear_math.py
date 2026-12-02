"""齿轮的数学层：渐开线齿廓的平面轮廓 + 挤出成实体，不依赖 bpy。

坐标：齿盘在 XY 平面内，轴向沿 Z（厚度方向）。

齿廓按标准齿轮的做法：
- **齿顶圆**（addendum）、**分度圆**（pitch）、**齿根圆**（dedendum）；
- 齿的两侧是渐开线 —— 但这里用**直线近似渐开线**（齿侧在分度圆处
  与半径成压力角），所以每个齿 = 齿根平台 + 两条斜齿侧 + 齿顶平台。
- 齿根处留一小段圆弧，齿顶留一小段平台，避免齿变成尖三角。

这样每个齿正好 4 个转折点，配合 `bump` 的方波布点思路，
顶点数完全可预测。
"""

import math

from . import solid_math

TAU = 2.0 * math.pi


class GearParams:
    """齿轮的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'teeth', 'module', 'pressure_angle',
        'thickness', 'bore_radius',
        'tip_chamfer', 'scale',
    )

    def __init__(self):
        self.teeth = 20             # 齿数
        self.module = 0.06          # 模数：分度圆直径 = module × teeth
        self.pressure_angle = 20.0  # 压力角（度），标准值 20°
        self.thickness = 0.08       # 齿盘厚度（沿 Z）
        self.bore_radius = 0.10     # 中心孔半径；0 = 实心
        self.tip_chamfer = 0.15     # 齿顶倒角占齿高的比例（0 = 尖角）
        self.scale = 1.0

    # ---- 由基本参数推出的三个直径 ----
    @property
    def pitch_radius(self):
        return self.module * self.teeth * 0.5

    @property
    def tip_radius(self):
        return self.pitch_radius + self.module          # 齿顶高 = 1 模数

    @property
    def root_radius(self):
        return max(0.02, self.pitch_radius - 1.25 * self.module)


def _gear_faces(p):
    """齿轮侧面轮廓的**每齿转折点角度**。

    返回 [(角度, 半径)]，一个齿 4 个点，按顺序绕一圈。
    齿以第 0 齿为中心，齿槽在齿与齿之间。

    角度按「齿顶平台 → 齿侧 → 齿根平台 → 齿侧」排布：
      齿顶平台：齿中心 ± tip_half
      齿根平台：齿间中心 ± root_half
    """
    n = max(3, int(p.teeth))
    step = TAU / n
    # 齿厚与齿槽宽：分度圆上齿厚约占 45%，留 55% 给齿槽（标准齿轮约对半，留点余量）
    pitch_half = step * 0.22
    tip_half = pitch_half * (1.0 - 0.55 * p.tip_chamfer)
    # 齿根平台必须留**正**宽度，否则齿数很少时四段转折点会重合 → 退化面
    root_half = max(step * 0.04, step * 0.5 - pitch_half * 1.35)
    tip_half = max(step * 0.02, tip_half)

    pts = []
    for k in range(n):
        c = k * step                      # 第 k 个齿的中心角
        pts.append((c - tip_half, p.tip_radius, 1))    # 齿顶平台左
        pts.append((c + tip_half, p.tip_radius, 1))    # 齿顶平台右
        g = c + step * 0.5                # 齿槽中心
        pts.append((g - root_half, p.root_radius, 0))  # 齿根平台左
        pts.append((g + root_half, p.root_radius, 0))  # 齿根平台右
    return pts


def count_vertices(p):
    """build_gear 会生成的顶点数，用来在实时重建前拦住过高的细分。"""
    n = max(3, int(p.teeth))
    ring = n * 4                     # 侧面一圈的转折点数
    total = 2 * ring                 # 上下两圈
    if min(max(0.0, p.bore_radius), p.root_radius * 0.85) > 1e-6:
        total += 2 * ring            # 中心孔：上下两圈
    else:
        total += 2                   # 实心：顶 / 底各一个封口中心点
    return total


def build_gear(p):
    """生成齿轮，返回 (verts, faces)。齿盘在 XY 平面、厚度沿 Z。"""
    n = max(3, int(p.teeth))
    h = max(1e-5, p.thickness) * 0.5
    prof = _gear_faces(p)
    m = len(prof)
    verts, faces = [], []

    def ring_at(z):
        base = len(verts)
        for ang, r, _kind in prof:
            verts.append((r * math.cos(ang), r * math.sin(ang), z))
        return base

    top = ring_at(h)
    bot = ring_at(-h)

    # ---------- 全部面都用 solid_math 的固定绕向工具生成 ----------
    # 侧面外壁（法线朝外）
    faces += solid_math.tube(m, top, bot, outward=True)

    # 中心孔必须小于齿根半径，否则会把齿盘掏空（几何退化成负体积）。
    bore = min(max(0.0, p.bore_radius), p.root_radius * 0.85)
    if bore > 1e-6:
        # 中心孔：上下各一圈内圈
        def inner_ring(z):
            base = len(verts)
            for ang, _r, _kind in prof:
                verts.append((bore * math.cos(ang), bore * math.sin(ang), z))
            return base

        itop = inner_ring(h)
        ibot = inner_ring(-h)
        # 孔壁：法线朝内（指向轴心）
        faces += solid_math.tube(m, itop, ibot, outward=False)
        # 顶面环带（朝 +Z）、底面环带（朝 -Z）
        faces += solid_math.annulus(top, itop, m, up=True)
        faces += solid_math.annulus(bot, ibot, m, up=False)
    else:
        # 实心：顶 / 底面各一个扇形封口
        ct = len(verts)
        verts.append((0.0, 0.0, h))
        cb = len(verts)
        verts.append((0.0, 0.0, -h))
        faces += solid_math.cap(ct, top, m, up=True)
        faces += solid_math.cap(cb, bot, m, up=False)
        itop = ibot = None

    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in v) for v in verts]
    return verts, faces
