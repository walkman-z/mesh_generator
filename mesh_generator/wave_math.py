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
        'gap',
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

        # 波间空闲：每个波只占所在段的 (1-gap) 宽度，其余保持笔直。
        # 0 = 波挤满整段（原来的行为）；0.4 = 每个波之间留一段平直区。
        self.gap = 0.0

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
    spans = [w / total for w in weights]
    bounds, acc = [], 0.0
    for span in spans:
        bounds.append((acc, acc + span))
        acc += span
    return bounds


def peak_bounds(params, n_peaks):
    """**单边褶**的段划分：每个段是一个独立的峰，不是峰谷交替。

    返回 [(峰起点, 峰终点)]。峰宽固定（= 1/n_peaks），
    gap 让峰后面多一段平直区 —— 因此能放下的峰数会变少，
    但**每个峰的宽度和形状完全不变**。
    """
    gap = max(0.0, getattr(params, 'gap', 0.0))
    unit = 1.0 / max(1, n_peaks)          # 一个峰的基准宽度
    period = unit * (1.0 + gap)           # 峰 + 空闲
    n_fit = max(1, int(1.0 / period + 1e-9))
    leftover = max(0.0, 1.0 - n_fit * period) / n_fit

    bounds, acc = [], 0.0
    for _ in range(n_fit):
        bounds.append((acc, acc + unit))
        acc += unit + unit * gap + leftover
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


def wave_value(local, seg):
    """正弦波形在段内的归一化值：峰段为正、谷段为负。

    方波不走这里 —— 它由 square_corners() 的转折点折线定义，
    连斜折痕都是折线的一部分，不是段内函数。
    """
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
    return u_new, wave_value(local, seg)


def _locate(u, bounds):
    """u 落在第几段、段内比例多少。bounds 升序且相邻不重叠。

    注意：段与段之间可能有**空隙**（波间空闲）。落在空隙里的 u 会返回
    上一段的 local=1（此时波形值为 0，保持笔直）。
    """
    lo, hi = 0, len(bounds) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if bounds[mid][0] <= u:
            lo = mid
        else:
            hi = mid - 1
    a, b = bounds[lo]
    span = b - a
    if span <= 1e-12:
        return lo, 1.0
    local = (u - a) / span
    return lo, min(max(local, 0.0), 1.0)


def _in_gap(u, bounds, gap):
    """u 是否落在某段之后的**空隙**里（那段只占 (1-gap)，剩下是空的）。"""
    if gap <= 1e-9:
        return False
    for i, (a, b) in enumerate(bounds):
        # 空隙 = [b, 段真正的终点)。段真正的终点 = 下一段起点（或 1.0）
        end = bounds[i + 1][0] if i + 1 < len(bounds) else 1.0
        if b - 1e-12 <= u < end - 1e-12:
            return True
    return False


def peak_shape(local, seg, params):
    """单边褶一个峰在段内比例 local 处的归一化高度（0..1）。

    和峰谷交替的波形共用“饱满度”语义，但这里只有峰、没有谷：
    - **正弦**：sin(π·local)，两端 0、中间 1；饱满度让中段横向变宽
      （峰更饱满），和对称模式的正弦定义一致。
    - **方波**：平台 + 两侧斜折痕。饱满度控制**平台宽度**：
      1.0 = 纯方波（平台占满、折痕竖直），调大平台更宽。

    返回 (归一化高度, 横向偏移)。横向偏移是该点在段内的新位置比例，
    段内不再等分时用它重新分配。
    """
    bulge = max(params.bulge, 0.05)
    mw = min(max(params.mid_width, 0.05), 0.95)

    # 正弦：饱满度让峰**横向变宽**（与对称模式语义一致）。
    # 做法：把段内比例 local 反向压缩 —— 峰的两个零点往外推，
    # 于是同样的正弦波形占更宽的范围、峰更饱满。
    #   local' = 0.5 + (local - 0.5) / bulge
    # bulge > 1 → local' 更靠近 0.5 → 正弦值更大、峰更宽。
    half_m = mw * 0.5
    lo, hi = 0.5 - half_m, 0.5 + half_m
    # 只缩放中段，两端仍从 0 开始（保证段边界处 y=0，峰与空隙平滑相接）
    if lo < local < hi:
        new_local = 0.5 + (local - 0.5) / bulge
    else:
        outer_lo = 0.5 - half_m / bulge
        outer_hi = 0.5 + half_m / bulge
        if local <= lo:
            t = local / lo if lo > 1e-9 else 0.0
            new_local = t * outer_lo
        else:
            t = (local - hi) / (1.0 - hi) if hi < 1.0 - 1e-9 else 0.0
            new_local = outer_hi + t * (1.0 - outer_hi)
    # new_local 越出 [0,1] 是正常的（饱满度大时峰伸进相邻段）。
    # 正弦在这些区间里本该是 0（段外是空隙），所以按 0 处理。
    if new_local < 0.0 or new_local > 1.0:
        y = 0.0
    else:
        y = sin(pi * new_local)
    return y, local


def one_side_square(u0, params, bounds):
    """单边褶的方波：**每个段 = 峰平台 + 零平台**，两者各绕自己中心缩放。

    与对称模式同一套饱满度语义（那里是峰平台 + 谷平台）：

        bulge = 1.0 : 峰占段前半、零占段后半 → 标准 50% 方波
        bulge > 1.0 : 两个平台同时变宽、越过段边界互相重叠
        bulge < 1.0 : 两个平台同时变窄

    段之后若 `gap > 0`，再追加一段零高度区（同样绕自己中心缩放）。

    所以 gap=0 时也是标准方波 —— 零平台在段内，不靠额外空隙。
    """
    nb = len(bounds)
    bulge = max(params.bulge, 0.05)

    # 收集每一段的「峰平台」和「零平台」区间
    peaks, zeros = [], []
    for seg, (a, b) in enumerate(bounds):
        span = b - a
        if span <= 1e-12:
            continue
        amp = params.amplitude * _seg_amp(seg, nb, params)
        quarter = span * 0.25
        h = quarter * bulge
        c_p = a + quarter          # 峰平台中心：段的前 1/4
        c_z = a + span * 0.75      # 零平台中心：段的后 3/4
        peaks.append((c_p - h, c_p + h, amp))
        zeros.append((c_z - h, c_z + h))

    # gap 给的额外空隙，也是一块零平台
    for seg in range(nb):
        if seg + 1 < nb:
            g_lo, g_hi = bounds[seg][1], bounds[seg + 1][0]
        else:
            g_lo, g_hi = bounds[seg][1], 1.0
        if g_hi - g_lo > 1e-12:
            c_g = (g_lo + g_hi) * 0.5
            h_g = (g_hi - g_lo) * 0.5 * bulge
            zeros.append((c_g - h_g, c_g + h_g))

    # 1) 峰平台命中 → 满幅
    for lo, hi, amp in peaks:
        if lo <= u0 <= hi:
            return u0, (-amp if params.flip else amp)

    # 2) 零平台命中 → 0
    for lo, hi in zeros:
        if lo <= u0 <= hi:
            return u0, 0.0

    # 3) 其余位置是斜边：在最近的峰平台与零平台之间线性插值
    #    找左右两侧最近的“参考点”：峰平台记为满幅、零平台记为 0
    marks = [(lo, hi, amp) for lo, hi, amp in peaks]
    marks += [(lo, hi, 0.0) for lo, hi in zeros]
    left = None      # (x, y)
    right = None
    for lo, hi, amp in marks:
        if hi < u0 and (left is None or hi > left[0]):
            left = (hi, amp)
        if lo > u0 and (right is None or lo < right[0]):
            right = (lo, amp)
    if left is not None and right is not None:
        t = (u0 - left[0]) / max(right[0] - left[0], 1e-9)
        y = left[1] + (right[1] - left[1]) * min(max(t, 0.0), 1.0)
    elif left is not None:
        y = left[1]
    elif right is not None:
        y = right[1]
    else:
        y = 0.0
    return u0, (-y if params.flip else y)


def _curve_peak(u0, params, bounds, rev):
    """单边褶在参数位置 u0 处的 (绝对横向位置, 法向位移)。

    每个段是一个完整的峰；段外是空闲区（y=0、不移动）。
    波形与饱满度的语义由 peak_shape() 决定，正弦和方波都支持。
    """
    if getattr(params, 'shape', 'SINE') == 'SQUARE':
        return one_side_square(u0, params, bounds)

    nb = len(bounds)
    for seg, (a, b) in enumerate(bounds):
        span = b - a
        if u0 < a - 1e-12:
            return u0, 0.0                  # 第一个峰之前的空隙
        if u0 <= b + 1e-12:
            local = (u0 - a) / span if span > 1e-12 else 0.0
            local = min(max(local, 0.0), 1.0)
            y_n, new_local = peak_shape(local, seg, params)
            amp = params.amplitude * _seg_amp(seg, nb, params)
            # 横向位置：按 new_local 在段内重新落位
            x = a + new_local * span
            y = y_n * amp
            return x, (-y if params.flip else y)
    return u0, 0.0                          # 最后一个峰之后的空隙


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

    gap = min(max(getattr(params, 'gap', 0.0), 0.0), 0.85)
    if _in_gap(u, bounds, gap):
        # 落在波与波之间的空隙：完全不动（不鼓起、也不滑动）
        return u0, 0.0

    seg, local = _locate(u, bounds)
    u_new, y_local = transform(u, params, nb, bounds=bounds[seg], local=local,
                               seg=seg)
    seg_t = seg / max(1, nb - 1) if nb > 1 else 0.0
    amp = params.amplitude * _grade(seg_t, params.amp_end, rev) * amp_jitter(seg, params)
    return u0 + (u_new - u), _apply_mode(y_local, params, amp)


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


def _apply_mode(y, params, amp=1.0):
    """把**归一化**波形值 y（±1）按模式映射成最终的法向位移。

    - 对称：y × amp（峰 +amp、谷 -amp）；
    - 单边：把 [-1,+1] 映射到 [0,+1] 再乘 amp —— 峰停在原位、谷推出一倍振幅；
    - flip：整体取反。

    调用方必须传**归一化** y 和该段的振幅 amp，不要预先乘好振幅再传进来，
    否则单边模式会按错误的量程换算（曾导致方波得到 +0.3..+0.7 的偏置）。
    """
    if params.one_side:
        v = 0.5 * (1.0 - y)             # 峰(+1) → 0；谷(-1) → 1
        return (-v if params.flip else v) * amp
    return (-y if params.flip else y) * amp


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
    if params.one_side:
        # **单边褶**：整条边是一串独立的峰（没有谷段）。
        # 段的划分与峰谷交替完全不同，所以单独算。
        # 不做等弧长重采样 —— 重采样会把峰顶切到采样点之间，波形就变了。
        bounds = peak_bounds(params, bump_count(params, closed))
        rev = params.reverse_gradient
        xs, ys = [], []
        for k in range(n_points):
            u0 = (k / n_points) if closed else (
                k / (n_points - 1) if n_points > 1 else 0.0)
            x, y = _curve_peak(u0, params, bounds, rev)
            xs.append(x - u0)
            ys.append(y)
        return list(zip(xs, ys))

    nb = bump_count(params, closed)
    bounds = segment_bounds(params, nb)
    rev = params.reverse_gradient
    edge_len = params._edge_len if params._edge_len else 1.0

    # 方形波走独立分支：转折点定义形状、转折点必须占用顶点。
    # 下面正弦的代码保持原样，不受影响。
    if getattr(params, 'shape', 'SINE') == 'SQUARE':
        return _square_points(n_points, params, closed, nb, bounds, edge_len)

    xs, ys = [], []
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
    """方波的**转折点折线** [(x, y)]，x 横向比例、y 高度。

    **饱满度**：峰平台的**两个转折点**绕它们的中点缩放、谷平台的两个转折点
    也绕它们的中点缩放（同一倍数）。所以：

    - 1.0  → 峰平台正好占满峰段、谷平台占满谷段 = **纯方波**；
    - >1.0 → 两个平台**同时变宽**，越过各自段边界、互相重叠，
             斜边在 x 轴上**折返**（不再是 x 的单调函数）；
    - <1.0 → 两个平台**同时变窄**，中间留出空隙。

    重叠时的样子（bulge>1）::

             ┌──────────┐          峰平台（宽）
                 ╲
                  ╲  ← 斜边向左折返
         ┌─────────╲──┐
         │            ╲          谷平台（也宽）
    """
    bulge = max(params.bulge, 0.05)

    pts = []
    i = 0
    while i < nb:
        a1, b1 = bounds[i]
        A = params.amplitude * _seg_amp(i, nb, params)
        sign = 1.0 if i % 2 == 0 else -1.0
        y = sign * A

        if i + 1 >= nb:
            # 最后一段（开链奇数段数）：水平线收尾，平台同样绕中心缩放
            c = (a1 + b1) * 0.5
            half = (b1 - a1) * bulge * 0.5
            pts.append((c - half, y))
            pts.append((c + half, y))
            break

        a2, b2 = bounds[i + 1]
        A2 = params.amplitude * _seg_amp(i + 1, nb, params)
        y2 = -sign * A2

        # 峰、谷两个平台各自绕**自己的中心**缩放 bulge 倍
        c1 = (a1 + b1) * 0.5
        h1 = (b1 - a1) * bulge * 0.5
        c2 = (a2 + b2) * 0.5
        h2 = (b2 - a2) * bulge * 0.5

        pts.append((c1 - h1, y))      # 峰平台左转折点
        pts.append((c1 + h1, y))      # 峰平台右转折点
        pts.append((c2 - h2, y2))     # 谷平台左转折点（斜边：峰右 → 谷左）
        pts.append((c2 + h2, y2))     # 谷平台右转折点
        i += 2
    return pts


def _square_points(n_points, params, closed, nb, bounds, edge_len):
    """方波布点：**转折点必须落在顶点上**，其余按开关决定怎么补。

    - `even_arc` 开：补点按**弧长**比例分配 → 三维间距均匀，
      斜边（弧长很长）也会分到点；
    - `even_arc` 关：**斜边上一个点都不排**，所有补点都落在水平平台上
      （按平台横向宽度分配）。这样 UV 上是纯粹的横向分段，
      斜边只保留两端的转折点、作为一条直线棱。

    转折点始终占用顶点（棱角不能被切掉），所以两种模式下形状一致，
    只有点密度分布不同。
    """
    pts = square_corners(params, nb, bounds, closed)
    if len(pts) < 2:
        return [(0.0, 0.0)] * n_points

    # 每段的权重：
    # - 均分开：按弧长（斜边很长，会分到点，三维间距均匀）；
    # - 均分关：斜边权重为 0（不排点），只按平台的横向宽度分配。
    lens = []
    for i in range(len(pts) - 1):
        dx = abs(pts[i + 1][0] - pts[i][0]) * edge_len
        dy = abs(pts[i + 1][1] - pts[i][1])
        if params.even_arc:
            lens.append(math.hypot(dx, dy))
        else:
            lens.append(dx if dy < 1e-12 else 0.0)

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
        out.append((x - u0, _apply_mode(y / (abs(params.amplitude) or 1.0),
                                       params, params.amplitude)))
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
