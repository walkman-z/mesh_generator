"""波浪化的数学层：把一排顶点推成饱满的正弦类波浪，不依赖 bpy，纯计算。

波形用**参数曲线**而不是 y=f(x) 的显式函数：

    θ(s) 按峰/谷宽度分段映射，然后
    x(θ) = θ − a·sin(2θ)
    y(θ) = sin(θ)

这正是用户手工做的那种形状：**把波峰中部（和波谷中部）左右对称的点绕质心
按 s 缩放**。缩放的结果就是峰、谷的中段在横向被拉宽、顶部变成宽而平缓的圆拱，
而过零区被压缩变陡。它写不出 y=f(x) 的闭式表达（用户说的“不能通过函数得到”），
但 a < 0.5 时 x 对 θ 单调递增，所以仍是一条单值曲线。

- a = 0 时是标准正弦；
- a 越大，峰与谷的中部越宽（a 上限 0.45，再大 x 就不再单调）。

另外两个设计点：

- **周期数按“峰 + 谷的总数”计**：填 4 就是 2 个峰 + 2 个谷。
- **按弧长均匀分点**：沿水平距离等分会把陡峭的过渡段画成稀疏的折线（振幅越大
  越明显）。这里先把曲线按弧长重采样，再让每个顶点落到等弧长的位置——
  因此顶点会同时沿**切向**滑动 + 沿**法向**位移，不只是上下推。

两种位移模式（用户的两个样例）：

- 对称（SYMMETRIC）：v ∈ [-1, 1]，波峰在缝线一侧、波谷在另一侧。
- 单边（ONESIDE）：只朝一侧推，v ∈ [0, 1]（波峰在原位、波谷推出去）。
"""

import math
from math import pi, sin, cos


class WaveParams:
    """波浪化的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'amplitude', 'count', 'peak_width', 'bulge',
        'one_side', 'flip', 'phase', 'arc_uniform',
    )

    def __init__(self):
        self.amplitude = 0.15      # 绝对长度（Blender 单位）
        # 峰 + 谷的总数；4 = 2 峰 + 2 谷
        self.count = 24
        self.peak_width = 0.5      # 峰占的比例：0.5 等宽，越大峰越宽谷越窄
        self.bulge = 0.55          # 饱满度：峰谷中段横向拉宽的程度，0 = 标准正弦
        self.one_side = False      # False = 两侧对称摆；True = 只朝一侧推
        self.flip = False          # 单边时反转推出方向
        self.phase = 0.0           # 相位（度）
        # 点的分布方式：
        #   False（默认）= 按**水平距离**等分 —— 峰谷被横向拉宽后，
        #                 那里依然有足够的点，不会显得稀疏；
        #   True         = 按**曲线弧长**等分 —— 相邻点实际距离相等，
        #                 但峰顶横向拉宽后那里的点会更稀。
        self.arc_uniform = False


# a 的上限：再大 x(θ) 就不再单调（dx/dθ = 1 − 2a·cos2θ 要恒 > 0）
_MAX_BULGE = 0.45


def _cycles(params):
    """完整正弦周期数 = (峰+谷总数)/2，向下取整到整数。

    半个周期在环形边上接不上，直边上也没有意义，所以奇数按偶数处理。
    """
    n = max(2, int(params.count))
    return max(1, n // 2)


def _theta(s, params):
    """把单个周期内的归一化位置 s∈[0,1) 映射到角度 θ∈[0,2π)。

    峰占 s 的前 peak_width，谷占其余——这就是“峰谷不对称”。
    sin(θ) 在 [0,π] 为正（峰）、[π,2π] 为负（谷）。
    """
    w = min(max(params.peak_width, 0.15), 0.85)
    if s < w:
        return pi * s / w
    return pi + pi * (s - w) / (1.0 - w)


def _x_of_theta(theta, a):
    """曲线的横向坐标：θ − a·sin(2θ)。

    a>0 时峰顶（θ=π/2）与谷底（θ=3π/2）附近 dx/dθ = 1 + 2a 更大，
    也就是那一段在横向上被拉宽；过零处 dx/dθ = 1 − 2a 更小，过渡变陡。
    """
    return theta - a * sin(2.0 * theta)


def _build_curve(params, n=4096):
    """密集采样整条曲线，返回 (xs, ys)，xs 严格递增、ys∈[-1,1]。"""
    cycles = _cycles(params)
    a = _MAX_BULGE * min(max(params.bulge, 0.0), 1.0)
    total_theta = 2.0 * pi * cycles
    # 相位偏移：以整条边为基准（不乘 cycles），这样不同周期数下同一相位值
    # 平移的视觉量一致。乘 cycles 会让 90° 在 2 个周期时变成 180°、看起来没动。
    shift = math.radians(params.phase)

    xs, ys = [], []
    for i in range(n + 1):
        u = i / n
        theta = _theta((u * cycles) % 1.0, params) + 2.0 * pi * math.floor(u * cycles)
        # 相位偏移只作用于波形本身（y），不能拿去平移 x —— 否则 x 会跑出
        # [0,1] 区间、甚至变成负的，弧长采样就全乱了。
        x = _x_of_theta(theta, a)
        xs.append(x / total_theta)
        ys.append(sin(theta + shift))
    # 归一化到 0..1（x 在 θ∈[0, 2π·cycles] 上单调，范围正好是 0..2π·cycles）
    lo, hi = xs[0], xs[-1]
    span = hi - lo or 1.0
    xs = [(x - lo) / span for x in xs]
    return xs, ys


def _lookup(xs, ys, x):
    """在单调的 (xs, ys) 上按 x 插值出 y。"""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    lo, hi = 0, len(xs) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if xs[mid] <= x:
            lo = mid
        else:
            hi = mid
    t = (x - xs[lo]) / (xs[hi] - xs[lo]) if xs[hi] > xs[lo] else 0.0
    return ys[lo] + (ys[hi] - ys[lo]) * t


def _apply_mode(y, params):
    """把 [−1,1] 的波形按模式映射成位移系数。"""
    if params.one_side:
        v = 0.5 * (1.0 - y)         # y=+1（峰）→ 0；y=−1（谷）→ 1
        return -v if params.flip else v
    return -y if params.flip else y


def points_for(n_points, params, closed, edge_length=1.0):
    """给一排 n 个顶点算出它们该去的位置。

    返回 (dup, dnorm)：每个元素是一对
    - dup：沿边方向的**切向位移**（占整条边长度的比例，可为正负）
    - dnorm：沿法向的位移（绝对长度）

    为什么会有切向位移：顶点原来沿边等距，但要让它们在**波形的弧长上**等距，
    就必须沿边滑动。振幅大、过渡陡时，若不滑动，斜边上只落得下 1~2 个点。
    """
    if n_points <= 0:
        return []

    xs, ys = _build_curve(params)
    amps = params.amplitude

    # 默认：按水平距离等分。峰与谷被横向拉宽后，那里依然铺满点，不会稀疏。
    # 这正是用户要的效果——只做法向位移，不沿边滑动。
    if not params.arc_uniform:
        out = []
        for k in range(n_points):
            u0 = (k / n_points) if closed else (
                k / (n_points - 1) if n_points > 1 else 0.0)
            y = _lookup(xs, ys, u0)
            out.append((0.0, _apply_mode(y, params) * amps))
        return out

    # 曲线在“水平长度 × 振幅”平面里的累积弧长
    acc = [0.0] * len(xs)
    for i in range(1, len(xs)):
        # dx 必须换算成实际长度（归一化 x × 边长），才能和实际振幅的 dy 相加。
        # 之前这里用了归一化 x 直接当长度，导致水平与垂直两个方向比例尺不一致，
        # 陡峭处被判成“更长的弧”，点全堆到那里，间距比达到 2.05。
        dx = (xs[i] - xs[i - 1]) * edge_length
        dy = (ys[i] - ys[i - 1]) * amps
        acc[i] = acc[i - 1] + math.hypot(dx, dy)
    total = acc[-1] or 1.0

    out = []
    for k in range(n_points):
        # 目标弧长位置
        if closed:
            target = total * (k / n_points)
        else:
            target = total * (k / (n_points - 1) if n_points > 1 else 0.0)
        # 二分查累积弧长
        lo, hi = 0, len(acc) - 1
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if acc[mid] <= target:
                lo = mid
            else:
                hi = mid
        seg = acc[hi] - acc[lo]
        t = (target - acc[lo]) / seg if seg > 1e-12 else 0.0
        x = xs[lo] + (xs[hi] - xs[lo]) * t
        y = ys[lo] + (ys[hi] - ys[lo]) * t

        u0 = (k / n_points) if closed else (k / (n_points - 1) if n_points > 1 else 0.0)
        out.append([x, y, u0])

    # 单调性保护：切向位置（x）必须严格递增，否则相邻点会互相穿插、
    # 网格被拧成麻花。振幅很大 + 饱满度很高时，纯弧长等分会让陡峭段
    # 吃掉过多弧长，x 出现回退。这种情况下退回“水平等分 + 弧长只用于
    # 在段内微调”的折中：用 u0 作为位置，y 仍按弧长查。
    xs_seq = [o[0] for o in out]
    if any(xs_seq[i + 1] <= xs_seq[i] + 1e-9 for i in range(len(xs_seq) - 1)):
        out = []
        for k in range(n_points):
            u0 = (k / n_points) if closed else (k / (n_points - 1) if n_points > 1 else 0.0)
            y = _lookup(xs, ys, u0)
            out.append([u0, y, u0])

    result = []
    for x, y, u0 in out:
        result.append((x - u0, _apply_mode(y, params) * amps))
    return result


def wave_info(params, n, closed):
    """面板上显示的状态：峰谷数、每峰/谷点数、提醒。"""
    cycles = _cycles(params)
    peaks = cycles * 2
    per = n / peaks if peaks else 0.0
    notes = []
    if int(params.count) % 2:
        notes.append("峰+谷总数为奇数，已按 {} 计（{} 峰 + {} 谷）".format(
            peaks, cycles, cycles))
    if per < 5.0:
        notes.append("每个峰/谷只有 {:.1f} 个点，波形偏粗糙（建议 ≥ 5，可先细分）".format(per))
    if closed and per < 3.0:
        notes.append("每个峰/谷不足 3 个点，环形边采不出完整波形")
    return {'cycles': cycles, 'peaks': peaks, 'per_peak': per, 'notes': notes}
