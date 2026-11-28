"""海螺/贝壳的数学层：不依赖 bpy，纯计算，便于离线测试。

模型基于 Fowler / Meinhardt / Prusinkiewicz《Modeling Seashells》(1992)
与《The Algorithmic Beauty of Seashells》的标准做法：

- 脊线（helicospiral）是纯对数螺线，以“圈”为单位 u 计，螺口在 u = 0：
      R(u) = a · g^u,  g = 每圈增长率；尖端一侧多绕 TIP_TURNS 圈让它自然收小
  高度与半径成正比：z = pitch · R，于是整条脊线自相似。
- 沿脊线扫掠一条生成曲线（generating curve）。生成曲线位于
  过轴线与脊线点的平面内（经典论文做法）：
      E1 = (cosθ, sinθ, 0)          径向
      E2 = Z 绕 E1 旋转「开口倾角」   近似竖直
- 表面点：
      S(θ, t) = C(θ) + ρ(θ) · (ox(t)·E1 + oy(t)·E2)
  其中 ρ(θ) = R(θ)·壳体厚度比·(可选正弦肋)，(ox, oy) 是截面形状。

增长率、壳体厚度比、轴向螺距三者是耦合的：螺环要在径向上贴住相邻螺环，
决定了厚度比；螺环要叠在前一个螺环上方，决定了螺距。三者各调各的几乎
凑不出壳形，所以默认由「增长率 / 截面高宽比 / 叠压率」自动推导
（effective_whorl_ratio、effective_pitch），也可以手动给定。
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

TIP_TURNS = 3  # 尖端在设定圈数之外多绕的圈数，让顶点半径小到可以收口

# 相邻螺环在径向上的嵌合量：下一圈内缘压进上一圈外缘的比例（占径向半轴）。
# 恰好相切时没有余量，截面一有倾角或采样一离散就会漏出缝；真实贝壳的
# 螺环是互相嵌合的，所以默认让下一圈压进去半个径向半轴。
SUTURE = 0.5


class ShellParams:
    """海螺/贝壳参数集合（纯数据，与算子属性一一对应）。"""

    __slots__ = (
        'a', 'growth', 'n_turns',                      # 脊线
        'pitch', 'whorl_ratio', 'whorl_overlap',       # 螺距与螺环粗细（0 = 自动）
        'shape', 'ellipse_ratio',                      # 生成曲线
        'aperture_pinch', 'tilt_deg', 'twist_deg',
        'profile', 'rib_amplitude', 'rib_count',       # 肋
        'cap_aperture',                                # 封口
        'segments_per_turn', 'ring_segments',          # 采样
        'scale',
    )

    def __init__(self):
        self.a = 1.0              # 基准半径：螺口处脊线的半径
        self.growth = 1.30        # 每圈增长率（半径 ×growth / 圈）
        self.n_turns = 6.5        # 圈数
        self.pitch = 0.0          # 轴向螺距系数；0 = 自动
        self.whorl_ratio = 0.0    # 壳体厚度比（截面径向半轴 / 脊线半径）；0 = 自动
        self.whorl_overlap = 0.18 # 叠压率：下一圈内缘压进上一圈顶面的深度比例
        self.shape = SHAPE_ELLIPSE
        self.ellipse_ratio = 2.2  # 截面竖直半轴 / 径向半轴；大于 1 时螺环竖长
        self.aperture_pinch = 0.25 # 螺口向内收窄（仅 APERTURE）
        self.tilt_deg = 10.0       # 开口倾角（截面绕径向的旋转）
        self.twist_deg = 0.0       # 生成曲线每圈扭转
        self.profile = PROFILE_RIBBED
        self.rib_amplitude = 0.04
        self.rib_count = 10
        self.cap_aperture = False
        self.segments_per_turn = 64
        self.ring_segments = 32
        self.scale = 1.0


def _growth(p):
    return max(p.growth, 1.0 + 1e-6)


def _growth_b(p):
    return math.log(_growth(p)) / (2 * pi)


def _vertical_ratio(p):
    """截面竖直半轴与径向半轴之比。"""
    return 1.0 if p.shape == SHAPE_CIRCLE else p.ellipse_ratio


def effective_whorl_ratio(p):
    """壳体厚度比。设为 0 时让下一圈螺环的内缘压进上一圈外缘 SUTURE 个径向半轴：

        g·R·(1 − w) = R·(1 + w) − SUTURE·w·R
    即 w = (g − 1) / (g + 1 − SUTURE)；SUTURE 为 0 时退化为恰好相切。
    """
    if p.whorl_ratio > 0.0:
        return p.whorl_ratio
    g = _growth(p)
    return (g - 1.0) / (g + 1.0 - SUTURE)


def effective_pitch(p):
    """轴向螺距系数（高度 / 半径）。设为 0 时让下一圈螺环搭在上一圈顶面上。

    在同一张子午面里看相邻两圈的截面：下一圈的内缘在径向上压进上一圈
    SUTURE 个径向半轴，该处上一圈顶面的高度是 b·sqrt(1 − SUTURE²)，
    b 是上一圈的竖直半高。叠压率 o 让内缘从顶面再下沉这个高度的 o 倍：
        o = 0    内缘恰好搭在顶面上，螺塔最高
        o → 1   内缘压到与上一圈同高，成为鹦鹉螺那样的平面螺
    于是每圈升高 Δz = (1 − o)·b·sqrt(1 − SUTURE²)，而每圈半径增加 R·(g − 1)，
    所以 pitch = Δz / (R·(g − 1))。截面带倾角时竖直半高还要乘 cos(倾角)。
    """
    if p.pitch > 0.0:
        return p.pitch
    g = _growth(p)
    o = min(max(p.whorl_overlap, 0.0), 0.995)
    top = math.sqrt(max(0.0, 1.0 - SUTURE * SUTURE))
    return ((1.0 - o) * effective_whorl_ratio(p) * _vertical_ratio(p)
            * math.cos(math.radians(p.tilt_deg)) * top / (g - 1.0))


def theta_range(p):
    """脊线的 θ 范围（弧度）：从尖端到螺口，螺口在 θ = 0。"""
    return -2 * pi * (max(p.n_turns, 0.05) + TIP_TURNS), 0.0


def spine(p, theta):
    """脊线上 theta（弧度，不大于 0）处的点。"""
    r = p.a * exp(_growth_b(p) * theta)
    return (r * cos(theta), r * sin(theta), effective_pitch(p) * r)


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
    r = p.a * exp(_growth_b(p) * theta)
    cx, cy, cz = r * cos(theta), r * sin(theta), effective_pitch(p) * r

    rho = r * effective_whorl_ratio(p)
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
    theta0, theta_max = theta_range(p)
    n_theta = max(8, int(math.ceil((p.n_turns + TIP_TURNS) * p.segments_per_turn)))
    n_t = max(8, p.ring_segments)

    verts = []
    # 尖端封口 = 第一环的质心；θ0 处 R 已经很小，环自然收成一个小口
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
    return _upright(verts, faces)


def _upright(verts, faces):
    """把壳翻成壳尖朝上、体螺层在底，底面落在 z = 0。

    脊线的高度随半径增大，直接生成的话壳尖在下。这里把 z 取反后整体上移，
    让最低点落在 z = 0；镜像会翻转面的朝向，所以同时反转每个面的顶点顺序，
    保持法线朝外。
    """
    top = max(v[2] for v in verts)
    return ([(x, y, top - z) for x, y, z in verts],
            [tuple(reversed(f)) for f in faces])
