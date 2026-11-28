"""褶边裙子的数学层：不依赖 bpy，纯计算，便于离线测试。

裙子看作一摞闭合环：
  * 裙身（腰头 + 裙体）每环顶点数固定为 n0，纯四边形；
  * 褶边按“级”逐级翻倍：第 L 级每环 n0·2^L 个顶点，
    级与级之间是一条 2:1 过渡带（三角 + 四边，或全四边）；
  * 褶边顶点做周期偏移，大周期和小周期的方向互相垂直：
        P(u, v) = S(u) + 轮廓(v) + N̂·A₁(v)·g₁(u) + D̂·A₂(v)·g₂(u)
    u 为环向参数（0..1），v 从缝线 0 到自由边 1，S(u) 是缝线上的点，
    N̂ 是褶边面的法向，D̂ 是面内从缝线指向自由边的坡向。
    大波沿法向（一进一出 / 一起一伏）；小波沿坡向（布料被来回推挤出的细褶）。
  * 小波只落在第二次细分之后的环上（第 2 级起）：第 1 级的环完全不受它影响，
    幅度从第 1、2 级的交界处为 0，线性长到自由边的满幅。

缝线处的外张角默认继承裙身：取裙身在裙摆处的张角（body_end_angle），
褶边与裙身在缝线处就是相切的。

周期数取任意整数都有效，只有上限：环是闭合的，整数个周期自然首尾相接；
但每个周期至少要有 2 个顶点才采得下来，否则采出来会变成另一个更低频的波。
大波从第一级环（n0·2 个顶点）开始，上限是 n0；小波从第二级环（n0·4 个顶点）
开始，上限是 2·n0。超出上限的按上限计（effective_waves），界面上的调整也会被
限制在这个范围内（clamp_waves）。
"""

import math
import random
from math import sin, cos, pi, radians

# 2:1 过渡带拓扑
TRANSITION_TRI = 'TRI'    # 每个粗环顶点下方一个三角 + 一个四边
TRANSITION_QUAD = 'QUAD'  # 全四边（拱石形四边形），粗环顶点数须为偶数


class RuffleParams:
    """褶边裙子的参数集合（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        # 裙身
        'waist_radius', 'hem_radius', 'skirt_length', 'waistband_height',
        'flare_power', 'body_rows', 'base_segments',
        # 褶边
        'levels', 'rows_per_level', 'ruffle_width',
        'seam_follow_body', 'flare_seam', 'flare_edge', 'row_bias', 'transition',
        # 波浪
        'waves_big', 'amp_big', 'phase_big', 'big_power',
        'waves_small', 'amp_small', 'phase_small',
        'jitter', 'seed',
        # 层数
        'tiers', 'tier2_scale', 'tier2_phase',
        # 其他
        'scale',
    )

    def __init__(self):
        self.waist_radius = 0.45     # 腰围半径
        self.hem_radius = 1.0        # 裙摆半径
        self.skirt_length = 0.8      # 裙长（不含腰头与褶边）
        self.waistband_height = 0.2  # 腰头高度，0 表示不做腰头
        self.flare_power = 1.0       # 裙摆曲线，1 = 直筒 A 字
        self.body_rows = 5           # 裙身行数
        self.base_segments = 48      # 裙身每圈顶点数 n0

        self.levels = 2              # 细分级数
        self.rows_per_level = 3      # 每级行数
        self.ruffle_width = 0.55     # 褶边宽度
        self.seam_follow_body = True # 缝线处外张角自动继承裙身在裙摆处的张角
        self.flare_seam = 55.0       # 缝线处外张角（度），仅在取消继承时使用
        self.flare_edge = 80.0       # 自由边外张角（度）：从缝线处的裙身张角摊到接近水平
        self.row_bias = 1.2          # 行距偏向缝线，大于 1 时缝线一侧更密
        self.transition = TRANSITION_TRI

        self.waves_big = 12          # 大周期：一圈的大波数
        self.amp_big = 0.22          # 大波在自由边的幅度
        self.phase_big = 0.0         # 大波相位（度）
        self.big_power = 0.9         # 大波幅度从缝线到自由边的增长指数
        self.waves_small = 48        # 小周期：一圈的细褶数，0 表示不加
        self.amp_small = 0.04        # 小波在自由边的幅度
        self.phase_small = 0.0       # 小波相位（度）
        self.jitter = 0.0            # 每个波幅度的随机起伏比例
        self.seed = 0                # 随机种子

        self.tiers = 1               # 褶边层数
        self.tier2_scale = 1.5       # 第二层宽度倍数
        self.tier2_phase = 90.0      # 第二层相位偏移（度）

        self.scale = 1.0


class CircleLoop:
    """水平圆形闭合环。

    sample(u) 返回 (S, T, H)：环上点、切向、沿表面向下的单位方向。
    外向 O = H × T，向上方向 Up = -H。褶边算法只依赖这三个量，
    以后换成任意网格循环边时只需提供同样的采样。
    """

    def __init__(self, radius, z):
        self.radius = radius
        self.z = z

    def sample(self, u):
        th = 2.0 * pi * u
        c, s = cos(th), sin(th)
        return (self.radius * c, self.radius * s, self.z), (-s, c, 0.0), (0.0, 0.0, -1.0)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


class _Wave:
    """一个周期分量 g(u) = w(u)·cos(2π·N·u + φ)。

    count 是调用方已经限制在有效范围内的周期数（见 effective_waves）。
    用 cos 且相位为 0 时波峰落在 u = 0 上。
    """

    def __init__(self, count, phase_deg, jitter, rng):
        self.count = max(1, int(count))
        self.shift = radians(phase_deg) / (2.0 * pi)  # 以周期为单位
        self.weights = ([1.0 + jitter * rng.uniform(-1.0, 1.0) for _ in range(self.count)]
                        if jitter > 0.0 else None)

    def value(self, u):
        x = (self.count * u + self.shift) % self.count
        v = cos(2.0 * pi * x)
        if self.weights is not None:
            # 每个波一个权重，在过零点处切换（该处 cos 为 0，函数保持连续）
            v *= self.weights[int(x + 0.75) % self.count]
        return v

    def pleat(self, u, peak_share=0.5, smooth=0.5):
        """折裥波形：一片片向外鼓起的褶片，片间是折痕。

            v = 2·cos(π s / 2)^p − 1,   p = 1 + 3·smooth

        s∈[0,1] 是褶内相位（0 = 褶顶中心，1 = 折痕中心）：
        - s=0 处 cos=1 → v=+1，且导数恒为 0，所以**褶顶始终是圆顶**；
        - s=1 处 cos=0 → v=−1；p 越大，那里的导数越接近 0，
          折痕从**尖 V** 过渡到**圆润的低谷**（smooth 参数控制）。

        peak_share 控制褶顶占的角度比例（0.5 = 褶顶与折痕各半）。
        幅度始终 ±1，与 p 无关。
        """
        w = min(max(peak_share, 0.2), 0.85)
        p = 1.0 + 3.0 * min(max(smooth, 0.0), 1.0)
        x = (self.count * u + self.shift) % self.count
        t = (x / self.count) % 1.0
        if t < w:
            s = t / w                      # 0..1：褶顶中心 → 折痕
        else:
            s = 1.0 - (t - w) / (1.0 - w)  # 1..0：折痕 → 下一个褶顶
        v = 2.0 * (cos(pi * s * 0.5) ** p) - 1.0
        if self.weights is not None:
            v *= self.weights[int(x + 0.75) % self.count]
        return v

    def pleated(self, u, peak_share):
        """折裥波形：先做余弦波动，再把**波峰与波谷各自在切向上缩放**。

        做法是分段线性重映射相位（不是整形幅值）：
            峰叶 t∈[0, w)：相位 −π/2 → +π/2
            谷叶 t∈[w, 1)：相位 +π/2 → 3π/2
        w = peak_share，0.5 时是标准余弦；>0.5 时峰占更多切向、谷被压窄。

        关键性质（这是“缩放”而非“压平”的原因）：
        - 两叶各自都是**完整的半余弦弧**，所以峰顶、谷底都保持圆润，
          不会像 tanh/幂函数那样把顶部压成平台；
        - 两叶交界处相位斜率从 π/w 跳到 π/(1−w)，导数不连续 →
          自然形成**尖折痕**，正是折裥的折线；
        - 幅度始终 ±1（只是重新分配切向长度）。
        """
        w = min(max(peak_share, 0.15), 0.88)
        x = (self.count * u + self.shift) % self.count
        t = (x / self.count) % 1.0
        if t < w:
            phi = -pi / 2 + pi * t / w
        else:
            phi = pi / 2 + pi * (t - w) / (1.0 - w)
        v = cos(phi)
        if self.weights is not None:
            v *= self.weights[int(x + 0.75) % self.count]
        return v


def _quad_band(faces, upper, lower, n):
    """两个同为 n 个顶点的环之间的 n 个四边形（法线朝外）。"""
    for i in range(n):
        j = (i + 1) % n
        faces.append((upper + i, lower + i, lower + j, upper + j))


def _transition_band(faces, upper, lower, n, style):
    """粗环 upper（n 个顶点）到细环 lower（2n 个顶点）的 2:1 过渡带。

    细环偶数号顶点与粗环顶点同相位（u = i/n），奇数号是新增的中点。
    """
    m = 2 * n
    if style == TRANSITION_QUAD and n % 2 == 0:
        # 每一对粗环顶点分配 4 个细环顶点：偶数号粗环顶点下方是拱石形
        # 四边形（两条斜边），奇数号下方是竖直边，中间夹两个梯形。
        for k in range(n // 2):
            c0 = upper + 2 * k
            c1 = c0 + 1
            c2 = upper + (2 * k + 2) % n
            a = 4 * k
            faces.append((c0, lower + (a - 1) % m, lower + a, lower + (a + 1) % m))
            faces.append((c0, lower + (a + 1) % m, lower + (a + 2) % m, c1))
            faces.append((c1, lower + (a + 2) % m, lower + (a + 3) % m, c2))
    else:
        for i in range(n):
            c = upper + i
            c1 = upper + (i + 1) % n
            f0, f1 = lower + 2 * i, lower + 2 * i + 1
            f2 = lower + (2 * i + 2) % m
            faces.append((c, f0, f1))
            faces.append((c, f1, f2, c1))


def _add_circle_ring(verts, n, radius, z):
    base = len(verts)
    for j in range(n):
        th = 2.0 * pi * j / n
        verts.append((radius * cos(th), radius * sin(th), z))
    return base


def body_end_angle(p):
    """裙身在裙摆处的张角（弧度）：最后一段裙身与竖直下垂方向的夹角。

    取的是网格里实际存在的最后一段（倒数第二环到裙摆环），不是轮廓曲线的导数，
    这样褶边接上去之后与裙身的面真正相切。
    """
    rows = max(1, int(p.body_rows))
    t_prev = (rows - 1) / rows
    r_prev = p.waist_radius + (p.hem_radius - p.waist_radius) * (t_prev ** p.flare_power)
    return math.atan2(p.hem_radius - r_prev, p.skirt_length / rows)


def seam_angle(p):
    """褶边在缝线处的外张角（弧度）：默认继承裙身，取消继承后取手动的值。"""
    return body_end_angle(p) if p.seam_follow_body else radians(p.flare_seam)


def _add_frill(verts, faces, p, loop, seam_base, n0, width, phase_shift, beta_seam, rng, info):
    """从缝线环 seam_base（n0 个顶点）向下长出一条褶边。

    第 k 行的环向参数 v_k = (k/K)^row_bias；第 L 级的环有 n0·2^L 个顶点。
    beta_seam 是缝线处的外张角（弧度）。
    """
    levels = max(1, int(p.levels))
    per_level = max(1, int(p.rows_per_level))
    total = levels * per_level

    # 周期数只在上限处受限：大波落在第一级环（n0·2 个顶点）上，小波落在第二级环（n0·4 个）上
    big = _Wave(max(1, _limited(p.waves_big, n0)), p.phase_big + phase_shift, p.jitter, rng)
    small_count = _limited(p.waves_small, 2 * n0)
    small = (_Wave(small_count, p.phase_small + phase_shift, p.jitter, rng)
             if small_count > 0 else None)
    if info is not None:
        info['waves_big'] = big.count
        info['waves_small'] = small.count if small else 0

    beta0 = beta_seam
    beta1 = radians(p.flare_edge)
    q_h = q_o = 0.0      # 轮廓在 (H, O) 基下的累计偏移
    v_prev = 0.0
    prev_base, prev_n = seam_base, n0
    # 小波只落在第 2 级起的环上。第 1 级的最后一行是它与第 2 级的交界，幅度为 0，
    # 往自由边线性长到满幅；细分级数为 1 时没有第 2 级，小波完全不出现。
    v_small = (per_level / total) ** p.row_bias

    for k in range(1, total + 1):
        v = (k / total) ** p.row_bias
        level = (k - 1) // per_level + 1
        n = n0 << level

        # 外张角随 v 变化，沿折线累积轮廓
        beta_mid = beta0 + (beta1 - beta0) * (v_prev + v) * 0.5
        step = width * (v - v_prev)
        q_h += step * cos(beta_mid)
        q_o += step * sin(beta_mid)
        cb = cos(beta0 + (beta1 - beta0) * v)
        sb = sin(beta0 + (beta1 - beta0) * v)

        a_big = p.amp_big * (v ** p.big_power)
        a_small = (p.amp_small * ((v - v_small) / (1.0 - v_small))
                   if small and level >= 2 else 0.0)

        base = len(verts)
        for j in range(n):
            u = j / n
            s, t, h = loop.sample(u)
            o = _cross(h, t)
            d = a_big * big.value(u)                          # 沿法向 N̂ = cb·O − sb·H
            e = a_small * small.value(u) if small else 0.0    # 沿坡向 D̂ = cb·H + sb·O，与 N̂ 垂直
            kh = q_h - sb * d + cb * e
            ko = q_o + cb * d + sb * e
            verts.append((s[0] + kh * h[0] + ko * o[0],
                          s[1] + kh * h[1] + ko * o[1],
                          s[2] + kh * h[2] + ko * o[2]))

        if n == prev_n:
            _quad_band(faces, prev_base, base, n)
        else:
            _transition_band(faces, prev_base, base, prev_n, p.transition)
        prev_base, prev_n, v_prev = base, n, v


def _base_ring_count(base_segments, transition):
    """裙身每圈顶点数（全四边过渡带要求偶数）。"""
    n0 = max(8, int(base_segments))
    if transition == TRANSITION_QUAD and n0 % 2:
        n0 += 1
    return n0


def _ring_count(p):
    return _base_ring_count(p.base_segments, p.transition)


def wave_limits(base_segments, transition):
    """（大周期数的上限，小周期数的上限）。

    周期数取任意整数都有效，只有上限：每个周期至少要有 2 个顶点才采得下来，
    所以上限是所在环顶点数的一半。大波从第一级环（n0·2 个顶点）开始，
    小波从第二级环（n0·4 个顶点）开始。
    """
    n0 = _base_ring_count(base_segments, transition)
    return n0, 2 * n0


def _limited(count, cap):
    return min(max(0, int(count)), cap)


def effective_waves(p):
    """实际使用的（大周期数，小周期数）：超出上限的按上限计。只看不改。"""
    big_max, small_max = wave_limits(p.base_segments, p.transition)
    return max(1, _limited(p.waves_big, big_max)), _limited(p.waves_small, small_max)


def clamp_waves(target):
    """把周期数限制到有效范围内并写回 target，返回是否有改动。

    target 可以是参数对象、算子或物体上的参数组，只要有同名的属性。
    """
    big, small = effective_waves(target)
    changed = False
    if int(target.waves_big) != big:
        target.waves_big = big
        changed = True
    if int(target.waves_small) != small:
        target.waves_small = small
        changed = True
    return changed


def count_vertices(p):
    """build_skirt 会生成的顶点数，用来在实时重建开始前拦住过高的细分。"""
    n0 = _ring_count(p)
    body = 1 + (1 if p.waistband_height > 0.0 else 0) + max(1, int(p.body_rows))
    levels = max(1, int(p.levels))
    per_level = max(1, int(p.rows_per_level))
    frill = sum(n0 << ((k - 1) // per_level + 1) for k in range(1, levels * per_level + 1))
    total = body * n0 + frill
    if int(p.tiers) >= 2:
        total += n0 + frill
    return total


def wave_info(p):
    """第一层褶边实际使用的周期数等提示信息，不生成网格。

    small_on 表示小波是否真的会出现：它只落在第 2 级起的环上，
    细分级数为 1 时没有第 2 级，小波不会出现。
    """
    big, small = effective_waves(p)
    return {'waves_big': big,
            'waves_small': small,
            'small_on': small > 0 and max(1, int(p.levels)) >= 2,
            'seam_angle': math.degrees(seam_angle(p))}


def build_skirt(p):
    """生成褶边裙子，返回 (verts, faces, info)。

    原点在腰头顶端中心，Z 轴向上。裙身与第一层褶边连成一张开放曲面，
    第二层褶边是挂在同一缝线内侧的独立曲面。
    """
    rng = random.Random(int(p.seed))
    n0 = _ring_count(p)
    rows_body = max(1, int(p.body_rows))

    verts, faces = [], []

    # 裙身：腰头 + 裙体，每环 n0 个顶点
    ring_bases = [_add_circle_ring(verts, n0, p.waist_radius, 0.0)]
    z = 0.0
    if p.waistband_height > 0.0:
        z -= p.waistband_height
        ring_bases.append(_add_circle_ring(verts, n0, p.waist_radius, z))
    for r in range(1, rows_body + 1):
        t = r / rows_body
        radius = p.waist_radius + (p.hem_radius - p.waist_radius) * (t ** p.flare_power)
        ring_bases.append(_add_circle_ring(verts, n0, radius, z - p.skirt_length * t))
    for a, b in zip(ring_bases, ring_bases[1:]):
        _quad_band(faces, a, b, n0)
    hem_z = z - p.skirt_length

    info = {}
    beta_seam = seam_angle(p)
    _add_frill(verts, faces, p, CircleLoop(p.hem_radius, hem_z),
               ring_bases[-1], n0, p.ruffle_width, 0.0, beta_seam, rng, info)
    info['seam_angle'] = math.degrees(beta_seam)

    if int(p.tiers) >= 2:
        gap = 0.02 * p.hem_radius + 1e-4
        base2 = _add_circle_ring(verts, n0, p.hem_radius - gap, hem_z)
        _add_frill(verts, faces, p, CircleLoop(p.hem_radius - gap, hem_z),
                   base2, n0, p.ruffle_width * p.tier2_scale, p.tier2_phase, beta_seam, rng, None)

    if p.scale != 1.0:
        verts = [(x * p.scale, y * p.scale, z * p.scale) for x, y, z in verts]
    return verts, faces, info
