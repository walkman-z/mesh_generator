"""波浪化的数学层：直接在网格边上做波峰/波谷中段的横向缩放，不依赖 bpy。

做法跟手工完全一样，不模拟曲线：

1. 把选中的这条边分成若干个**波峰段**和**波谷段**（一共 count 个）；
2. 每段有自己的中心位置和宽度；
3. 段**中段**里的点，以段中心为原点沿**横向**（沿边方向）按 bulge 缩放：
       d' = d × bulge        d 是点到段中心的横向距离
   bulge = 1 不缩放；bulge > 1 时中段的点被推向两侧，
   **天然会越过本段的起点**、伸进相邻段里（相邻峰因此互相探入）。
4. 剩下的过渡段：把中段之外的点线性铺在“中段外沿”与“段边界”之间。

然后每个点的**法向位移**由它在本段里的相位决定（正弦），
中段越宽 → 峰值区域越宽。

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
    )

    def __init__(self):
        self.amplitude = 0.15
        # 峰 + 谷的总数：4 = 2 峰 + 2 谷
        self.count = 24
        # 饱满度：中段点绕段中心的横向缩放倍数。
        # 1.0 = 不动；越大中段越宽；> 1 时中段会伸出本段起点。
        self.bulge = 1.0
        # 中段占一段的比例（被缩放的那部分）
        self.mid_width = 0.6
        self.one_side = False
        self.flip = False
        self.phase = 0.0


def bump_count(params, closed):
    """实际的峰/谷总数。

    环形闭合边强制偶数（半段接不上）；开链允许任意整数。
    """
    n = max(2, int(params.count))
    if closed and n % 2:
        n -= 1
    return max(2, n)


def segment_positions(n_bumps, closed):
    """每一段的中心位置（0..1）与半宽。

    段在整条边上均匀排列：第 k 段的中心 = (k + 0.5) / n_bumps。
    """
    half = 0.5 / n_bumps
    centers = [(k + 0.5) / n_bumps for k in range(n_bumps)]
    return centers, half


def transform(u, params, n_bumps):
    """u 是横向位置，n_bumps 是实际段数（由调用方按闭/开链决定）。"""
    """把一个点的横向位置 u（0..1）变换到缩放后的位置。

    返回 (u_new, y)：
    - u_new 是横向位置（可能超出 [0,1]，那是正常的“越过边界”）
    - y ∈ [-1,1] 是这一段里的归一化位移（峰段为正、谷段为负）
    """
    mw = min(max(params.mid_width, 0.05), 0.95)
    s = max(0.0, params.bulge)

    # 定位到段
    seg = int(u * n_bumps)
    seg = min(seg, n_bumps - 1)
    local = u * n_bumps - seg          # 段内位置 0..1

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

    u_new = (seg + new_local) / n_bumps
    # 段内相位：峰段用 0..1 的半正弦，谷段取负
    y = sin(pi * local)
    if seg % 2:
        y = -y
    return u_new, y


def _apply_mode(y, params):
    """把 [−1,1] 的波形按模式映射成位移系数。"""
    if params.one_side:
        v = 0.5 * (1.0 - y)         # 峰 → 0；谷 → 1
        return -v if params.flip else v
    return -y if params.flip else y


def points_for(n_points, params, closed):
    """给一排 n 个顶点算出 (切向位移比例, 法向位移)。

    - 切向位移比例：顶点要沿边滑动的距离（占整条边长度的比例）。
      中段被缩放时点会滑动，s>1 时甚至滑过本段起点。
    - 法向位移：沿边法向推出去的距离（已乘振幅）。
    """
    if n_points <= 0:
        return []
    nb = bump_count(params, closed)
    amps = params.amplitude
    out = []
    for k in range(n_points):
        u0 = (k / n_points) if closed else (
            k / (n_points - 1) if n_points > 1 else 0.0)
        u_src = (u0 + params.phase / 360.0) % 1.0
        u_new, y = transform(u_src, params, nb)
        out.append((u_new - u_src, _apply_mode(y, params) * amps))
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
    return {'bumps': nb, 'per_bump': per, 'notes': notes}
