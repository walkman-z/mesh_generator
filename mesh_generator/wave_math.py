"""波浪化的数学层：直接在网格边上做波峰/波谷中段的横向缩放，不依赖 bpy。

做法跟手工完全一样，不模拟曲线：

1. 把选中的这条边分成若干个**波峰段**和**波谷段**（一共 count 个）；
2. 每段有自己的中心位置和宽度；
3. 段**中段**里的点，以段中心为原点沿**横向**（沿边方向）按 bulge 缩放：
       d' = d × bulge        d 是点到段中心的横向距离
   bulge = 1 不缩放；bulge > 1 时中段的点被推向两侧，
   **天然会越过本段的起点**、伸进相邻段里（相邻峰因此互相探入）。
4. 剩下的过渡段：把中段之外的点线性铺在“中段外沿”与“段边界”之间。

然后每个点的**法向位移**由它在本段里的相位决定，有两种波形：
- **正弦**：`sin(π·local)`，两端归零、中间到满幅，是圆滑的波浪；
- **方形**：整段恒为满幅，只在段边界处跳变，得到平台 + 陡直折痕，
  像手工折出来的刀褶（真实褶裙就是这样）。

「周期数」是峰 + 谷的**总数**：4 = 2 峰 + 2 谷。
开链允许任意整数；环形闭合边强制偶数（首尾才接得上）。
"""

import math
from math import pi, sin


class WaveParams:
    """波浪化的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'amplitude', 'count', 'bulge', 'mid_width',
        'one_side', 'flip', 'phase',
        'width_end', 'amp_end', 'count_end', 'reverse_gradient',
        'jitter', 'seed',
        'shape',
        '_edge_len',       # 这条边的实际长度，等弧长重采样用（非面板参数）
        'even_arc',        # 是否按弧长均分顶点
    )

    def __init__(self):
        self.amplitude = 0.15
        # 峰 + 谷的总数：2 = 1 峰 + 1 谷（默认）
        self.count = 2
        # 饱满度：中段点绕段中心的横向缩放倍数。
        # 1.0 = 不动；越大中段越宽；> 1 时中段会伸出本段起点。
        self.bulge = 1.0
        # 中段占一段的比例（被缩放的那部分）
        self.mid_width = 0.6
        self.one_side = False
        self.flip = False
        self.phase = 0.0

        # --- 渐变（从边的一端到另一端）---
        # 三个“终点倍数”：起点的值固定为 1，终点的值由这里给。
        # 都填 1.0 表示不渐变。reverse_gradient 把方向反过来。
        self.width_end = 1.0     # 段宽倍数的终点值（>1 时末端段更宽）
        self.amp_end = 1.0       # 振幅倍数的终点值（>1 时末端波更高）
        self.count_end = 1.0     # 点数密度的终点值（>1 时末端分到更多点）
        self.reverse_gradient = False

        # --- 随机起伏 ---
        # 每个峰/谷的振幅在 1±jitter 之间随机浮动，避免过于单调。
        # 随机数由 (seed, 段号) 决定，所以同一个种子永远得到同一个形状（幂等）。
        self.jitter = 0.0
        self.seed = 0

        # 波形：'SINE' = 正弦；'SQUARE' = 方形（平台 + 陡直折痕）
        self.shape = 'SINE'

        # 这条边的实际长度（Blender 单位）。法向位移是绝对长度、
        # 横向位移是占边长的比例，两者只有在知道边长时才能合成弧长。
        self._edge_len = 0.0

        # 按弧长均分顶点：振幅大时参数等分会让点挤在峰顶、波峰波谷之间空荡，
        # 展开 UV 会拉伸。开启后点沿曲线真实等距（代价：横向间距不再相等）。
        self.even_arc = True


def bump_count(params, closed):
    """实际的峰/谷总数。

    环形闭合边强制偶数（半段接不上）；开链允许任意整数。
    """
    n = max(2, int(params.count))
    if closed and n % 2:
        n -= 1
    return max(2, n)


def _warp(t, end):
    """把 [0,1] 上的均匀位置按渐变重映射。

    end = 1 时原样返回；end > 1 时 t 小的部分被压缩（起点那侧变窄）。
    用幂函数实现：t^p，其中 p = log(end)/log(2)... 不直观，改用更稳的形式：
        t' = t^(1/end)   —— end>1 时 t' 在 t 小时更小 → 起点侧段更窄
    这样起点固定为 1 倍、终点为 end 倍，且单调。
    """
    if abs(end - 1.0) < 1e-9 or end <= 0.0:
        return t
    return t ** (1.0 / end)


def segment_bounds(params, n_bumps):
    """每段的 [起点, 终点]（0..1），按两项渐变分配宽度。

    两个因素相乘得到每段的**点密度**权重（段越窄 → 同样的点数铺得越密）：
    - width_end：末端波更宽 → 该段的横向范围更大；
    - count_end：末端点更密 → 该段的横向范围更小（同样点数挤在更窄的跨度里）。

    所以横向跨度 ∝ width_end / count_end。起点都按 1 倍算，末端按各自倍数。
    """
    rev = params.reverse_gradient
    w_end = max(0.05, params.width_end)
    c_end = max(0.05, params.count_end)
    weights = []
    for k in range(n_bumps):
        # 用段的**起点**位置算权重，这样第一段正好 1 倍、最后一段正好 end 倍
        t = k / max(1, n_bumps - 1) if n_bumps > 1 else 0.0
        if rev:
            t = 1.0 - t
        # 宽度按 width_end 增长、同时被 count_end（密度）反向压缩
        w = (w_end ** t) / (c_end ** t)
        weights.append(w)
    total = sum(weights) or 1.0
    bounds, acc = [], 0.0
    for w in weights:
        span = w / total
        bounds.append((acc, acc + span))
        acc += span
    return bounds


def amp_jitter(seg, params):
    """第 seg 段的振幅倍数：在 1±jitter 之间，由 (seed, seg) 确定。

    用段号直接映射成一个伪随机数，**不用 random 模块的全局状态**——
    规则与 Blender 的其它随机参数一致：同种子同结果，改参数不会乱跳。
    """
    if params.jitter <= 1e-9:
        return 1.0
    # 32 位整数散列（splitmix 风格），保证相邻段差别足够大
    x = (int(params.seed) * 0x9E3779B1 + int(seg) * 0x85EBCA77 + 0x165667B1) & 0xFFFFFFFF
    x ^= x >> 15
    x = (x * 0x2545F491) & 0xFFFFFFFF
    x ^= x >> 13
    unit = x / 0xFFFFFFFF                     # 0..1
    return 1.0 + (unit * 2.0 - 1.0) * min(max(params.jitter, 0.0), 1.0)


def _seg_amp(seg, nb, params):
    """该段的振幅倍数：渐变 × 随机起伏。方波与正弦共用同一个定义。"""
    seg_t = seg / max(1, nb - 1) if nb > 1 else 0.0
    return _grade(seg_t, params.amp_end, params.reverse_gradient) * amp_jitter(seg, params)


def fold_width(params):
    """【已废弃】旧的方形波折痕宽度。现在方波的形状由 square_corners() 定义，
    宽度只由饱满度决定，**不使用中段占比 mid_width**。保留此函数仅为兼容旧记录。

    饱满度 1.0 时是 0：纯方波，折痕竖直。
    饱满度放大时折痕展开成斜线 —— 这正是手工把方波“拉宽”的样子。

    折痕必须有宽度才能做弧长均分：纯方波的折痕高度（2×振幅）常常比平台
    还长（振幅 0.4、6 段时占 67% 的弧长），按弧长均分会把点全吸到折痕上。
    """
    mw = min(max(params.mid_width, 0.05), 0.95)
    return min(max(mw * 0.5 * (max(params.bulge, 1.0) - 1.0), 0.0), 0.45)


def wave_value(local, seg, params):
    """段内的归一化波形值：峰段为正、谷段为负。

    - 正弦：`sin(π·local)`，两端 0、中间到 1，段与段之间平滑相接；
    - 方形：前段是水平平台，末尾 fold_width() 那一段斜着过渡到下一段的
      反号值。折痕宽度为 0 时就是纯方波（竖直跳变）。

    两种波形共用同一套“段”，所以随机起伏、振幅渐变、单边模式都可以叠加。
    """
    if getattr(params, 'shape', 'SINE') == 'SQUARE':
        fold = fold_width(params)
        if fold <= 1e-9 or local <= 1.0 - fold:
            y = 1.0
        else:
            t = min(max((local - (1.0 - fold)) / fold, 0.0), 1.0)
            y = 1.0 - 2.0 * t
    else:
        y = sin(pi * local)
    return -y if seg % 2 else y


def _grade(t, end, reverse):
    """渐变倍数：t=0 时为 1，t=1 时为 end（reverse 时反过来）。"""
    if abs(end - 1.0) < 1e-9:
        return 1.0
    x = (1.0 - t) if reverse else t
    return 1.0 + (end - 1.0) * x


def transform(u, params, n_bumps, bounds=None, local=None, seg=None):
    """u 是横向位置，n_bumps 是实际段数（由调用方按闭/开链决定）。

    bounds/local 可由调用方直接给出（段宽渐变时段的边界不再等分）。
    """
    """把一个点的横向位置 u（0..1）变换到缩放后的位置。

    返回 (u_new, y)：
    - u_new 是横向位置（可能超出 [0,1]，那是正常的“越过边界”）
    - y ∈ [-1,1] 是这一段里的归一化位移（峰段为正、谷段为负）
    """
    mw = min(max(params.mid_width, 0.05), 0.95)
    s = max(0.0, params.bulge)

    # 定位到段
    if bounds is None:
        seg = int(u * n_bumps)
        seg = min(seg, n_bumps - 1)
        local = u * n_bumps - seg      # 段内位置 0..1
        a = seg / n_bumps
        span = 1.0 / n_bumps
    else:
        a, b = bounds
        span = b - a
        # 段号由调用方给出（_locate 已经定位过）；没给就按等宽段近似。
        # 以前这里每次重算 segment_bounds 并线性扫描，重采样时会被调用上千次。
        if seg is None:
            seg = min(int(u * n_bumps), n_bumps - 1)

    # 方形波的“饱满度”已经由折痕宽度（fold_width）表达，不再叠加横向缩放：
    # 再缩放一次会把点推出段外、相邻段互相穿插。
    if getattr(params, 'shape', 'SINE') == 'SQUARE':
        return a + local * span, wave_value(local, seg, params)

    # 中段 [c-half_m, c+half_m]，其余是过渡
    half_m = mw * 0.5
    lo, hi = 0.5 - half_m, 0.5 + half_m
    if lo < local < hi:
        # 中段：绕段中心横向缩放。这正是手工“从质心缩放”的做法。
        new_local = 0.5 + (local - 0.5) * s
    else:
        # 过渡段：[0, lo] 映射到 [0, outer_lo]、[hi, 1] 映射到 [outer_hi, 1]。
        # outer_lo 可能小于 0、outer_hi 可能大于 1 —— 那正是“中段伸出本段起点”
        # 的表现，**不做截断**，否则整段会挤在边界上、一堆点堆在同一点。
        outer_lo = 0.5 - half_m * s
        outer_hi = 0.5 + half_m * s
        if local <= lo:
            # [0, lo] → [0, outer_lo]：local 是相对段起点的位置
            t = local / lo if lo > 1e-9 else 0.0
            new_local = t * outer_lo
        else:
            # [hi, 1] → [outer_hi, 1]：(local-hi)/(1-hi) 才是段内比例
            t = (local - hi) / (1.0 - hi) if hi < 1.0 - 1e-9 else 0.0
            new_local = outer_hi + t * (1.0 - outer_hi)

    u_new = a + new_local * span
    # 段内的波形值：峰段为正、谷段为负（正弦或方形，见 wave_value）
    return u_new, wave_value(local, seg, params)


def _locate(u, bounds):
    """u 落在第几段、段内比例多少。bounds 升序且相邻不重叠。"""
    lo, hi = 0, len(bounds) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if bounds[mid][0] <= u:
            lo = mid
        else:
            hi = mid - 1
    a, b = bounds[lo]
    span = b - a
    local = (u - a) / span if span > 1e-12 else 0.0
    return lo, min(max(local, 0.0), 1.0)


def _curve_point(u0, params, nb, bounds, rev, closed):
    """参数位置 u0 处，波形把点推到的**绝对横向位置** x 与法向位移 y。

    x 是相对这条边起点的比例（可以越出 0..1，那是饱满度的“伸出段外”）。
    """
    u = u0 + params.phase / 360.0
    wrapped = u % 1.0
    if not closed and wrapped == 0.0 and u > 0.0:
        # 开链末端不要折回起点：它属于最后一段
        u = 1.0
    else:
        u = wrapped

    seg, local = _locate(u, bounds)
    u_new, y_local = transform(u, params, nb, bounds=bounds[seg], local=local,
                               seg=seg)
    seg_t = seg / max(1, nb - 1) if nb > 1 else 0.0
    amp = params.amplitude * _grade(seg_t, params.amp_end, rev) * amp_jitter(seg, params)
    return u0 + (u_new - u), _apply_mode(y_local, params) * amp


def _resample_even(n_points, params, nb, bounds, rev, closed, edge_len,
                   vertical=True):
    """沿波形曲线按**等弧长**取 n_points 个点，返回 [(x, y)]。

    顶点只能沿边滑动、不能新增，所以“点均匀”只能是重排它们的横向位置：
    先细采样整条曲线，累计弧长，再按等分弧长反查位置。

    切向与法向是正交的，所以相邻两点的三维距离就是
    `hypot(Δx·边长, Δy)`——不需要额外的几何信息。
    """
    # 采样密度：要跟着**振幅/边长的比例**走——起伏越大、曲线越弯，
    # 弧长在参数上的分布越不均匀，采样太稀会把长段切歪。
    # 上限防止顶点很多时变慢。
    # 采样点必须落在**曲线**上，而曲线在峰顶附近参数密度极高（振幅越大越尖），
    # 均匀取参数会把峰顶切掉。所以按“每段至少多少个采样点”来定密度，
    # 再设一个总上限防止顶点很多时变慢。
    bend = abs(params.amplitude) / max(edge_len, 1e-6)
    M = int(max(600, n_points * 6, nb * 120 * (1.0 + 6.0 * bend)))
    M = min(M, 20000)
    xs = [0.0] * (M + 1)
    ys = [0.0] * (M + 1)
    for i in range(M + 1):
        xs[i], ys[i] = _curve_point(i / M, params, nb, bounds, rev, closed)

    cum = [0.0] * (M + 1)
    for i in range(M):
        dx = (xs[i + 1] - xs[i]) * edge_len
        dy = ys[i + 1] - ys[i]
        # vertical=False 时只沿横向累计（方形波用）：竖直折痕不该分到长度，
        # 否则点会全被吸到折痕上
        cum[i + 1] = cum[i] + (math.hypot(dx, dy) if vertical else abs(dx))
    total = cum[M]

    if total <= 1e-12:
        return [(xs[i * M // max(1, n_points - 1)], ys[i * M // max(1, n_points - 1)])
                for i in range(n_points)]

    # 开链：首尾正好落在曲线两端；环形：n 段等分，首尾自动接上
    step = total / (n_points if closed else max(1, n_points - 1))
    out = []
    j = 0
    for k in range(n_points):
        target = step * k
        while j < M and cum[j + 1] < target:
            j += 1
        if j >= M:
            x, y = xs[M], ys[M]
        else:
            seg_len = cum[j + 1] - cum[j]
            t = (target - cum[j]) / seg_len if seg_len > 1e-12 else 0.0
            x = xs[j] + (xs[j + 1] - xs[j]) * t
            y = ys[j] + (ys[j + 1] - ys[j]) * t
        out.append((x, y))
    return out


def _apply_mode(y, params):
    """把 [−1,1] 的波形按模式映射成位移系数。"""
    if params.one_side:
        v = 0.5 * (1.0 - y)         # 峰 → 0；谷 → 1
        return -v if params.flip else v
    return -y if params.flip else y


def points_for(n_points, params, closed):
    """给一排 n 个顶点算出 (沿边滑动比例, 法向位移)。

    顶点按**弧长**均匀分布，而不是按参数位置均匀分布。
    原因：振幅一大，参数等分的点在波峰附近会挤成一堆、波峰到波谷之间
    却没几个点，展开 UV 时会严重拉伸。按弧长等分则每一段长度相同。

    做法：
    1. 先用参数等分算出一条连续曲线（波形、饱满度、渐变、随机都在里面）；
    2. 沿这条曲线累计弧长，按等分弧长反查参数位置；
    3. 返回每个顶点相对**原始**位置的位移。

    顶点只能滑动不能新增，所以要“均匀”只能重排横向位置。
    “沿边滑动”这一项因此可能不再接近 0（振幅大时本来就必须滑动才均匀）。
    """
    if n_points <= 0:
        return []
    nb = bump_count(params, closed)
    bounds = segment_bounds(params, nb)
    rev = params.reverse_gradient
    edge_len = params._edge_len if params._edge_len else 1.0

    # 方形波走独立分支：转折点定义形状、转折点必须占用顶点。
    # 下面正弦的代码保持原样，不受影响。
    if getattr(params, 'shape', 'SINE') == 'SQUARE':
        return _square_points(n_points, params, closed, nb, bounds, edge_len)

    xs, ys = [], []
    if params.even_arc and getattr(params, 'shape', 'SINE') == 'SQUARE':
        # 方形波按**水平长度**均分，不按三维弧长。
        # 它的折痕是竖直的、高度可达 2×振幅，占去了大部分三维弧长；
        # 按三维弧长均分会把七八个点堆在同一条竖直折痕上（x 几乎相同），
        # 折起来就是一堵薄墙。对 UV 展开来说，正确的度量本来就是水平展开
        # 长度——竖直折痕在展开后宽度为 0，不该分到点。
        samples = _resample_even(n_points, params, nb, bounds, rev, closed,
                                 edge_len, vertical=False)
        for k, (x, y) in enumerate(samples):
            u0 = (k / n_points) if closed else (
                k / (n_points - 1) if n_points > 1 else 0.0)
            xs.append(x - u0)
            ys.append(y)
        return list(zip(xs, ys))

    if params.even_arc:
        # 沿曲线按等弧长重排横向位置
        samples = _resample_even(n_points, params, nb, bounds, rev, closed, edge_len)
        for k, (x, y) in enumerate(samples):
            u0 = (k / n_points) if closed else (
                k / (n_points - 1) if n_points > 1 else 0.0)
            xs.append(x - u0)
            ys.append(y)
        return list(zip(xs, ys))

    # 关闭等弧长：按参数等分（横向严格等距），只在法向上推
    for k in range(n_points):
        u0 = (k / n_points) if closed else (
            k / (n_points - 1) if n_points > 1 else 0.0)
        x, y = _curve_point(u0, params, nb, bounds, rev, closed)
        xs.append(x - u0)
        ys.append(y)
    return list(zip(xs, ys))


def square_corners(params, nb, bounds, closed=False):
    """方波的**转折点折线** [(x, y)]，x 横向比例、y 归一化高度。

    一个周期（峰段 + 谷段）的构成：:

        峰平台 ──┐
                 ╲   ← 斜折痕
                  ╲__┴── 谷平台
                        ╲
                         └── 下一个峰

    **饱满度**（与正弦波同一套语义：峰绕自己中心缩放）：
    - 1.0  → 峰占周期 50%、谷占 50%、无斜边 = **纯方波**；
    - 调大 → 峰平台横向吃掉更多周期（→92%），谷被挤到 →8%，中间出现斜折痕；
    - 调小 → 峰平台变窄（→8%），谷变宽。

    份额随饱满度**连续**变化（不是分段跳变），所以 2 / 4 / 8 各不相同。
    """
    bulge = max(params.bulge, 0.05)
    if bulge >= 1.0:
        w = (bulge - 1.0) / bulge            # 0..1，平滑趋近 1
    else:
        w = -(1.0 - bulge)                    # 负值：朝“变窄”方向

    # 峰平台占**周期**的份额。0.5 ± 0.42 → 0.92 / 0.08
    t_frac = 0.50 + 0.42 * w
    # 剩余份额在“谷平台”和“两侧斜边”之间分：
    # 偏离纯方波越多，斜边占比越大（纯方波时斜边为 0，谷吃满剩余）
    rest = 1.0 - t_frac
    c_frac = min(rest * 0.5, rest * 0.55 * abs(w))   # 单侧斜边
    b_frac = max(0.0, rest - 2.0 * c_frac)           # 谷平台

    pts = []
    for seg in range(nb):
        a, b = bounds[seg]
        A = params.amplitude * _seg_amp(seg, nb, params)
        sign = 1.0 if seg % 2 == 0 else -1.0
        y = sign * A

        if seg + 1 >= nb:
            # 最后一段（开链奇数段数时）：直接一条水平线收尾
            pts.append((a, y))
            pts.append((b, y))
            break

        nxt = bounds[seg + 1]
        A2 = params.amplitude * _seg_amp(seg + 1, nb, params)
        y2 = -sign * A2

        P = nxt[1] - a                        # 本周期的横向宽度
        T, C, B = P * t_frac, P * c_frac, P * b_frac
        cx = (a + b) * 0.5                    # 峰段中心（绕它缩放）
        x0 = cx - T * 0.5                     # 峰平台起点
        x1 = x0 + T                           # 峰平台终点
        x2 = x1 + C                           # 斜边落回谷底
        x3 = x2 + B                           # 谷平台终点

        pts.append((x0, y))
        pts.append((x1, y))
        pts.append((x2, y2))
        pts.append((x3, y2))

    if not closed and pts:
        lo = min(p[0] for p in pts)
        hi = max(p[0] for p in pts)
        if lo < 0.0 or hi > 1.0:
            # 开链：溢出的部分等比压回 [0,1]，形状比例保持不变
            span = hi - lo
            if span > 1e-9:
                pts = [((x - lo) / span, y) for x, y in pts]
    return pts


def _square_points(n_points, params, closed, nb, bounds, edge_len):
    """方波布点：**转折点必须落在顶点上**，其余按开关决定怎么补。

    - `even_arc` 开：补点按**弧长**比例分配 → 三维间距均匀，
      竖直折痕（弧长很长）也会分到点；
    - `even_arc` 关：补点按**横向宽度**分配 → 横向等距，
      竖直折痕横向宽为 0，因此只有两端转折点、中间不补点。

    转折点始终占用顶点（棱角不能被切掉），所以两种模式下形状一致，
    只有点密度分布不同。
    """
    pts = square_corners(params, nb, bounds, closed)
    if len(pts) < 2:
        return [(0.0, 0.0)] * n_points

    # 每段的权重：均分开按弧长，均分关按横向宽度
    if params.even_arc:
        lens = []
        for i in range(len(pts) - 1):
            dx = (pts[i + 1][0] - pts[i][0]) * edge_len
            dy = pts[i + 1][1] - pts[i][1]
            lens.append(math.hypot(dx, dy))
    else:
        lens = [abs(pts[i + 1][0] - pts[i][0]) * edge_len
                for i in range(len(pts) - 1)]

    cum = [0.0]
    for L in lens:
        cum.append(cum[-1] + L)

    n_corner = len(pts)
    if n_corner >= n_points:
        idx = [round(i * (n_corner - 1) / max(1, n_points - 1))
               for i in range(n_points)]
        sel = [pts[i] for i in idx]
    else:
        spare = n_points - n_corner
        tot = sum(lens) or 1.0
        alloc = [int(spare * L / tot) for L in lens]
        diff = spare - sum(alloc)
        order = sorted(range(len(alloc)), key=lambda i: -lens[i])
        k = 0
        while diff != 0 and order:
            i = order[k % len(order)]
            if diff > 0:
                alloc[i] += 1
                diff -= 1
            elif alloc[i] > 0:
                alloc[i] -= 1
                diff += 1
            k += 1

        sel = [pts[0]]
        for i in range(n_corner - 1):
            n_fill = alloc[i]
            for t in range(1, n_fill + 1):
                f = t / (n_fill + 1)
                # 段内是直线段，按比例插值即可（权重已决定“等分”的度量）
                sel.append((pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f,
                            pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f))
            sel.append(pts[i + 1])

    out = []
    for k, (x, y) in enumerate(sel):
        u0 = (k / n_points) if closed else (
            k / (n_points - 1) if n_points > 1 else 0.0)
        out.append((x - u0, _apply_mode(y, params)))
    return out


def wave_info(params, n, closed):
    """面板上显示的状态：峰谷数、每段点数、提醒。"""
    nb = bump_count(params, closed)
    per = n / nb if nb else 0.0
    notes = []
    if closed and int(params.count) % 2:
        notes.append("环形闭合边填了奇数 {}，已按 {} 计（首尾才能接上）".format(
            int(params.count), nb))
    if per < 3.0:
        notes.append("每段只有 {:.1f} 个点，波形偏粗糙（建议 ≥ 3，可先细分）".format(per))
    if params.bulge > 1.6 and params.mid_width > 0.5:
        notes.append("饱满度较高，峰底的点会伸出本段起点（相邻峰互相探入）")
    if params.jitter > 0.5:
        notes.append("随机起伏较大，各波峰高度会明显不一致（换种子可得另一种）")
    return {'bumps': nb, 'per_bump': per, 'notes': notes}
