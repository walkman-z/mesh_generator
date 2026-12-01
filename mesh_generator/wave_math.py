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


def wave_value(local, seg, params):
    """段内的归一化波形值：峰段为正、谷段为负。

    - 正弦：`sin(π·local)`，两端 0、中间到 1，段与段之间平滑相接；
    - 方形：整段恒为 1，只在段的边界处换向。相邻两段因此由一条陡直的
      折痕相连，平台保持水平 —— 与手工折出的刀褶一致。

    两种波形共用同一套“段”与切向位移（饱满度），所以随机起伏、振幅渐变、
    单边模式都可以叠加。
    """
    if getattr(params, 'shape', 'SINE') == 'SQUARE':
        y = 1.0
    else:
        y = sin(pi * local)
    return -y if seg % 2 else y


def _grade(t, end, reverse):
    """渐变倍数：t=0 时为 1，t=1 时为 end（reverse 时反过来）。"""
    if abs(end - 1.0) < 1e-9:
        return 1.0
    x = (1.0 - t) if reverse else t
    return 1.0 + (end - 1.0) * x


def transform(u, params, n_bumps, bounds=None, local=None):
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
        # seg 由调用方用 bounds 索引决定；这里只用来判断峰/谷
        seg = next(i for i, (x, y) in enumerate(segment_bounds(params, n_bumps))
                   if x <= u < y or i == n_bumps - 1)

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


def _apply_mode(y, params):
    """把 [−1,1] 的波形按模式映射成位移系数。"""
    if params.one_side:
        v = 0.5 * (1.0 - y)         # 峰 → 0；谷 → 1
        return -v if params.flip else v
    return -y if params.flip else y


def points_for(n_points, params, closed):
    """给一排 n 个顶点算出 (切向位移比例, 法向位移)。

    做法：
    1. **段宽**按 width_end 渐变分配（一端窄、一端宽）；
    2. 每个顶点按 u0 找到它落在哪一段、段内比例多少；
    3. 段内做中段缩放（饱满度）得到新的横向位置；
    4. **振幅**按 amp_end 渐变（该点所在位置的振幅倍数）；
    5. **点数**按 count_end 渐变：在对点数密度高的那一端，把段内的
       参数分布也拉伸（等价于让那端分到更多顶点）。

    - 切向位移比例：顶点沿边要滑动的距离（占整条边长度的比例）。
    - 法向位移：沿边法向推出去的距离（已乘振幅）。
    """
    if n_points <= 0:
        return []
    nb = bump_count(params, closed)
    amps = params.amplitude
    bounds = segment_bounds(params, nb)
    rev = params.reverse_gradient

    out = []
    for k in range(n_points):
        u0 = (k / n_points) if closed else (
            k / (n_points - 1) if n_points > 1 else 0.0)
        u = u0 + params.phase / 360.0
        wrapped = u % 1.0
        if not closed and wrapped == 0.0 and u > 0.0:
            # 开链末端（u0=1）不要折回起点：它属于**最后一段**。
            # 折回去会让末点拿到第一段的波形值与符号——正弦在 0 和 1 处
            # 都是 0 所以看不出来，方形波会直接显示成相反的符号。
            u = 1.0
        else:
            u = wrapped

        # 落在第几段、段内比例
        seg = 0
        for i, (a, b) in enumerate(bounds):
            if a <= u < b or i == nb - 1:
                seg = i
                break
        a, b = bounds[seg]
        span = b - a
        local = (u - a) / span if span > 1e-12 else 0.0
        local = min(max(local, 0.0), 1.0)

        seg_t = seg / max(1, nb - 1) if nb > 1 else 0.0

        # 段内中段缩放（饱满度）
        u_new, y = transform(u, params, nb, bounds=(a, b), local=local)

        # 振幅渐变（同样用段起点位置）+ 每段随机起伏
        amp_scale = _grade(seg_t, params.amp_end, rev) * amp_jitter(seg, params)
        out.append((u_new - u, _apply_mode(y, params) * amps * amp_scale))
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
