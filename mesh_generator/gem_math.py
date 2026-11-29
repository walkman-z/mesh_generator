"""宝石的数学层：真实刻面宝石的几何（冠部 + 腰部 + 亭部），不依赖 bpy。

真实宝石的切割结构（以圆形明亮式 brilliant cut 为代表）：

        ┌── 台面 (table)          ← 顶面，八角/圆形平面
       ╱ ╲ 冠部 (crown)            ← 一圈冠部刻面，从台面向外倾斜下到腰部
      │   │
      ├───┤ 腰部 (girdle)          ← 最宽处，一圈薄边
       ╲ ╱ 亭部 (pavilion)         ← 尖端朝下的锥形，刻面汇于底尖
        ∨   底尖 (culet)

参数化要点：
- 冠部可以有 1~2 圈刻面（单圈或双层），每圈有自己的角度；
- 亭部同理，1~2 圈；
- 腰部可以是一个薄圆柱边（有厚度），也可以收成一条棱（无厚度）；
- 台面可以占腰部半径的一定比例（table_size）；
- 形状：正圆（round）、椭圆、方形（princess 的基础）、八角形等，
  统一用一种“径向形状函数”描述横截面轮廓。

**所有刻面都是平面**：每个刻面用独立的四边形/三角形，法线朝外，
这样渲染时才有宝石的硬边反光。不做平滑着色。

坐标：腰部在 z = 0，冠部朝 +Z，亭部朝 -Z，原点在中心。
"""

import math
from math import sin, cos, pi


class GemParams:
    """宝石的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'shape', 'sides', 'girdle_radius',
        'table_size', 'crown_height', 'crown_angle', 'crown_facets',
        'girdle_height',
        'pavilion_depth', 'pavilion_angle', 'pavilion_facets',
        'culet_size', 'twist',
        'smooth_shade', 'scale',
    )

    def __init__(self):
        self.shape = 'ROUND'        # 轮廓形状：ROUND / OVAL / SQUARE / OCTAGON
        self.sides = 8              # 主刻面数（冠部/亭部的棱数）
        self.girdle_radius = 1.0    # 腰部半径

        self.table_size = 0.55      # 台面半径 / 腰部半径
        self.crown_height = 0.16    # 冠部高度；0 表示由 crown_angle 自动推算
        self.crown_angle = 34.0     # 冠部刻面与水平的夹角（度），crown_height=0 时用
        self.crown_facets = 2       # 冠部刻面圈数：1 或 2

        self.girdle_height = 0.03   # 腰部薄边的高度；0 表示收成一条棱

        self.pavilion_depth = 0.0   # 亭部深度；0 表示由 pavilion_angle 自动推算
        self.pavilion_angle = 41.0  # 亭部刻面与水平的夹角（度）
        self.pavilion_facets = 2    # 亭部刻面圈数：1 或 2
        self.culet_size = 0.0       # 底尖半径；0 表示收成一点

        self.twist = 0.0            # 整体绕 Z 旋转（度）
        # 刻面宝石必须平面着色，否则丢了硬边反光；参数保留是为了和别的生成器一致
        self.smooth_shade = False
        self.scale = 1.0


# 形状：返回单位方向上的 “径向缩放”，让轮廓从圆变成椭圆/方/八角
def _shape_scale(shape, theta):
    """给定极角，返回该形状的半径系数（1.0 = 腰部半径的原值）。

    ROUND   恒为 1
    OVAL    沿 X 拉长：sqrt 形式的前后压扁
    SQUARE  用超椭圆 (|cos|^n + |sin|^n)^(-1/n) 做出圆角方形
    OCTAGON 八角形：取 8 个方向上的正多边形边界
    """
    if shape == 'OVAL':
        # 椭圆：a 方向 1.25 倍、b 方向 0.8 倍，用极坐标表达
        a, b = 1.25, 0.8
        c, s = cos(theta), sin(theta)
        return 1.0 / math.sqrt((c / a) ** 2 + (s / b) ** 2)
    if shape == 'SQUARE':
        # 超椭圆，指数越大越接近正方形；4.5 兼顾“圆角方”
        c, s = abs(cos(theta)), abs(sin(theta))
        n = 4.5
        return (c ** n + s ** n) ** (-1.0 / n)
    if shape == 'OCTAGON':
        # 正 N 边形：|cos(θ - 最近面法向)| 的倒数（限制在面内）
        n = 8
        step = 2.0 * pi / n
        # 把角度折到 [-step/2, step/2]
        d = (theta + step * 0.5) % step - step * 0.5
        return cos(step * 0.5) / cos(d)
    return 1.0


def _outline_pts(p, n, radius_scale, twist_deg=0.0):
    """一圈轮廓上的 n 个点，按给定半径与整体旋转生成。"""
    tw = math.radians(p.twist + twist_deg)
    pts = []
    for k in range(n):
        th = tw + 2.0 * pi * k / n
        r = p.girdle_radius * radius_scale * _shape_scale(p.shape, th - math.radians(p.twist))
        pts.append((r * cos(th), r * sin(th)))
    return pts


def _ring(verts, pts, z):
    """把一圈二维点放到高度 z 上，返回起始下标。"""
    base = len(verts)
    for (x, y) in pts:
        verts.append((x, y, z))
    return base


def _bridge(faces, a, b, n, closed=True):
    """两圈之间的 n 个四边形（a 在下、b 在上）。"""
    last = n if closed else n - 1
    for k in range(last):
        k2 = (k + 1) % n
        faces.append((a + k, a + k2, b + k2, b + k))


def _fan(faces, center, ring, n, up=True):
    """一圈到中心点的三角扇形。

    绕向必须与相邻的侧面带相反，否则共用边会同向、在 Blender 里就是非流形。
    侧面带是 (a+k, a+k2, b+k2, b+k)，走 a+k → a+k2，所以：
    - 顶面（up=True）扇形要走 ring+k2 → ring+k，即 (center, k2, k)
    - 底面（up=False）扇形要走 ring+k → ring+k2，即 (center, k, k2)
    """
    for k in range(n):
        k2 = (k + 1) % n
        if up:
            faces.append((center, ring + k2, ring + k))
        else:
            faces.append((center, ring + k, ring + k2))


def _auto_crown_height(p):
    """冠部高度：从腰部半径差与角度算出来。"""
    if p.crown_height > 1e-9:
        return p.crown_height
    dr = p.girdle_radius * (1.0 - p.table_size)
    return dr * math.tan(math.radians(max(1.0, p.crown_angle)))


def _auto_pavilion_depth(p):
    """亭部深度：从腰部半径差与角度算出来。"""
    if p.pavilion_depth > 1e-9:
        return p.pavilion_depth
    return p.girdle_radius * (1.0 - p.culet_size) * \
        math.tan(math.radians(max(1.0, p.pavilion_angle)))


def count_vertices(p):
    """build_gem 会生成的顶点数，用来在实时重建前拦住过高的细分。

    圈的构成：
      台面 1 圈 + 冠部 (crown_facets-1) 圈 + 腰部上沿 1 圈
      [+ 腰部下沿 1 圈，girdle_height>0 时]
      + 亭部 (pavilion_facets-1) 圈 + 底尖 1 点（或一圈，culet_size>0）
    """
    n = max(4, int(p.sides))
    crown_rings = 1 + max(0, int(p.crown_facets) - 1)
    pav_rings = max(0, int(p.pavilion_facets) - 1)
    girdle_rings = 2 if p.girdle_height > 1e-9 else 1
    # 底尖有半径时，亭部多收紧一圈（那一圈本身就是小平面）
    if p.culet_size > 1e-9:
        pav_rings += 1
    rings = crown_rings + girdle_rings + pav_rings
    total = n * rings
    total += 1          # 台面中心点
    total += 1          # 底尖中心点
    return total


def build_gem(p):
    """生成刻面宝石，返回 (verts, faces)。

    腰部在 z=0，冠部朝 +Z、亭部朝 -Z。所有面都是平面刻面（不平滑）。
    """
    n = max(4, int(p.sides))
    crown_facets = max(1, int(p.crown_facets))
    pav_facets = max(1, int(p.pavilion_facets))
    crown_h = _auto_crown_height(p)
    pav_d = _auto_pavilion_depth(p)
    gh = max(0.0, p.girdle_height)

    verts, faces = [], []
    rings = []          # 依次记下每一圈的 (起始下标, 半径系数)

    # --- 冠部：从台面往下到腰部上沿 ---
    # 台面半径
    table_r = min(max(p.table_size, 0.02), 0.98)
    rings.append((_ring(verts, _outline_pts(p, n, table_r), crown_h), table_r))
    # 冠部中间的刻面圈（crown_facets=2 时有一圈过渡）
    for i in range(1, crown_facets):
        t = i / crown_facets
        r = table_r + (1.0 - table_r) * t
        z = crown_h * (1.0 - t)
        rings.append((_ring(verts, _outline_pts(p, n, r), z), r))
    # 腰部上沿
    rings.append((_ring(verts, _outline_pts(p, n, 1.0), gh * 0.5), 1.0))

    # --- 腰部下沿（有厚度时）---
    if gh > 1e-9:
        rings.append((_ring(verts, _outline_pts(p, n, 1.0), -gh * 0.5), 1.0))

    # --- 亭部：从腰部往下收 ---
    # 最后一圈只有当底尖有半径（culet_size>0）时才生成；
    # 否则最后一圈会缩到半径 0、8 个顶点全重合在原点，再扇到中心点就是零面积面。
    pav_steps = pav_facets
    if p.culet_size <= 1e-9:
        pav_steps = pav_facets - 1        # 少收一圈，最后交给中心点
    for i in range(1, pav_steps + 1):
        t = i / pav_facets
        r = 1.0 + (p.culet_size - 1.0) * t
        z = -pav_d * t
        rings.append((_ring(verts, _outline_pts(p, n, r), z), r))

    # 圈之间的面
    for (a, _ra), (b, _rb) in zip(rings, rings[1:]):
        _bridge(faces, a, b, n)

    # 台面封口（朝上）
    top_c = len(verts)
    verts.append((0.0, 0.0, crown_h))
    _fan(faces, top_c, rings[0][0], n, up=True)

    # 底尖封口（朝下）
    last_ring, last_r = rings[-1]
    if p.culet_size <= 1e-9:
        # 收成一点
        bot_c = len(verts)
        verts.append((0.0, 0.0, -pav_d))
        _fan(faces, bot_c, last_ring, n, up=False)
    else:
        # 小平面底尖
        bot_c = len(verts)
        verts.append((0.0, 0.0, -pav_d))
        _fan(faces, bot_c, last_ring, n, up=False)

    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in v) for v in verts]
    return verts, faces
