"""海螺/贝壳的数学层：不依赖 bpy，纯计算，便于离线测试。

模型基于 Fowler / Meinhardt / Prusinkiewicz《Modeling Seashells》(1992)
与《The Algorithmic Beauty of Seashells》的标准做法：

- 脊线（helicospiral）是对数螺线，从半径 0 起卷：
      R(θ) = a · (e^{b·θ} − 1),  b = ln(增长率) / 2π
  高度同样指数增长：z(θ) = pitch · (e^{b·θ} − 1)
- 沿脊线扫掠一条生成曲线（generating curve）。生成曲线位于
  过轴线与脊线点的平面内（经典论文做法）：
      E1 = (cosθ, sinθ, 0)          径向
      E2 = Z 绕 E1 旋转「开口倾角」   近似竖直
- 表面点：
      S(θ, t) = C(θ) + ρ(θ) · (ox(t)·E1 + oy(t)·E2)
  其中 ρ(θ) = R(θ)·壳体厚度比·(可选正弦肋)，(ox, oy) 是截面形状。
"""

import math
from math import sin, cos, exp, pi, radians

# 截面（生成曲线）形状
SHAPE_CIRCLE = 'CIRCLE'      # 正圆
SHAPE_ELLIPSE = 'ELLIPSE'    # 椭圆
SHAPE_APERTURE = 'APERTURE'  # 椭圆 + 向内收窄的螺口

# 剖面类型（沿脊线方向的半径调制）
PROFILE_SMOOTH = 'SMOOTH'  # 光滑
PROFILE_RIBBED = 'RIBBED'  # 正弦肋（每圈 rib_count 条，跨圈径向对齐）


class ShellParams:
    """海螺/贝壳参数集合（纯数据，与算子属性一一对应）。"""

    __slots__ = (
        'a', 'growth', 'n_turns', 'pitch',       # 脊线
        'whorl_ratio', 'shape', 'ellipse_ratio', # 生成曲线
        'aperture_pinch', 'tilt_deg', 'twist_deg',
        'profile', 'rib_amplitude', 'rib_count', # 肋
        'cap_aperture',                          # 封口
        'segments_per_turn', 'ring_segments',    # 采样
        'scale',
    )

    def __init__(self):
        self.a = 1.0              # 基准半径
        self.growth = 1.9         # 每圈增长率（半径 ×growth / 圈）
        self.n_turns = 4.5         # 圈数
        self.pitch = 0.32          # 轴向螺距系数
        self.whorl_ratio = 0.42    # 壳体厚度比（截面半径 / 脊线半径）
        self.shape = SHAPE_APERTURE
        self.ellipse_ratio = 0.70  # 椭圆短轴 / 长轴
        self.aperture_pinch = 0.35 # 螺口向内收窄（仅 APETURE）
        self.tilt_deg = 14.0       # 开口倾角（截面绕径向的旋转）
        self.twist_deg = 0.0       # 生成曲线每圈扭转
        self.profile = PROFILE_RIBBED
        self.rib_amplitude = 0.05
        self.rib_count = 9
        self.cap_aperture = False
        self.segments_per_turn = 64
        self.ring_segments = 32
        self.scale = 1.0


def _growth_b(p):
    return math.log(p.growth) / (2 * pi)


def spine(p, theta):
    """脊线上 theta（弧度）处的点。"""
    b = _growth_b(p)
    e = exp(b * theta) - 1.0
    r = p.a * e
    z = p.pitch * e
    return (r * cos(theta), r * sin(theta), z)


def _frame(theta, tilt):
    """截面标架：E1 径向，E2 为 Z 绕 E1 旋转 tilt（弧度）。"""
    c, s = cos(theta), sin(theta)
    e1 = (c, s, 0.0)
    # E2' = Z·cos(tilt) + (E1×Z)·sin(tilt)，其中 E1×Z = (sinθ, -cosθ, 0)
    e2 = (s * sin(tilt), -c * sin(tilt), cos(tilt))
    return e1, e2


def _angdiff(t, center):
    """t 与 center 之间的环向角差（0..π）。"""
    d = abs((t - center) % (2 * pi))
    return min(d, 2 * pi - d)


def _section(p, t):
    """单位截面偏移 (ox, oy)，位于 E1/E2 平面。"""
    if p.shape == SHAPE_CIRCLE:
        return (cos(t), sin(t))
    ox, oy = cos(t), p.ellipse_ratio * sin(t)
    if p.shape == SHAPE_APERTURE:
        # 在 t≈π（朝向轴线的内侧）附近收窄，形成螺口
        pinch = 1.0 - p.aperture_pinch * exp(-(_angdiff(t, pi) ** 2) / 0.15)
        ox *= pinch
    return (ox, oy)


def surface_point(p, theta, t):
    """贝壳表面点：脊线点 + 截面偏移。"""
    b = _growth_b(p)
    e = exp(b * theta) - 1.0
    r = p.a * e
    cx, cy, cz = r * cos(theta), r * sin(theta), p.pitch * e

    rho = r * p.whorl_ratio
    if p.profile == PROFILE_RIBBED and p.rib_count > 0:
        rho *= 1.0 + p.rib_amplitude * sin(p.rib_count * theta)

    e1, e2 = _frame(theta, radians(p.tilt_deg))
    ox, oy = _section(p, t)
    if p.twist_deg:
        a = radians(p.twist_deg) * theta / (2 * pi)
        ox, oy = ox * cos(a) - oy * sin(a), ox * sin(a) + oy * cos(a)

    k = rho * p.scale
    return (
        cx + k * (ox * e1[0] + oy * e2[0]),
        cy + k * (ox * e1[1] + oy * e2[1]),
        cz + k * (ox * e1[2] + oy * e2[2]),
    )


def build_mesh_data(p):
    """生成 (顶点列表, 面索引列表)。面为 3 或 4 元组（from_pydata 兼容）。

    顶点布局：[尖端顶点] + n_θ 个截面环（每环 n_t 点）
              + 可选的开口封口中心点。
    """
    n_theta = max(8, int(math.ceil(p.n_turns * p.segments_per_turn)))
    n_t = max(8, p.ring_segments)
    theta_max = p.n_turns * 2 * pi
    # 从极小的 θ0 开始：R(θ0)≈0，尖端自然收口
    theta0 = theta_max * 0.005 + 1e-4

    verts = []
    # 尖端封口 = 第一环的质心
    ring0 = [surface_point(p, theta0, 2 * pi * j / n_t) for j in range(n_t)]
    tip = [sum(v[k] for v in ring0) / n_t for k in range(3)]
    verts.append(tip)
    for i in range(n_theta + 1):
        theta = theta0 + (theta_max - theta0) * i / n_theta
        for j in range(n_t):
            verts.append(surface_point(p, theta, 2 * pi * j / n_t))

    def idx(i, j):
        return 1 + i * n_t + j  # +1 跳过尖端顶点

    faces = []
    # 尖端扇面（朝 -θ 方向的外侧）
    for j in range(n_t):
        j2 = (j + 1) % n_t
        faces.append((0, idx(0, j), idx(0, j2)))
    # 侧面四边形（法线朝外）
    for i in range(n_theta):
        for j in range(n_t):
            j2 = (j + 1) % n_t
            faces.append((idx(i, j), idx(i + 1, j), idx(i + 1, j2), idx(i, j2)))
    # 可选的开口封口
    if p.cap_aperture:
        last = [surface_point(p, theta_max, 2 * pi * j / n_t) for j in range(n_t)]
        center = [sum(v[k] for v in last) / n_t for k in range(3)]
        verts.append(center)
        ci = len(verts) - 1
        base = idx(n_theta, 0)
        for j in range(n_t):
            j2 = (j + 1) % n_t
            faces.append((ci, base + j2, base + j))
    return verts, faces
