"""波浪化的数学层：把一排顶点按周期推成正弦波浪，不依赖 bpy，纯计算。

与「边界褶边」不同，这里**不生成任何几何**——它只算每个顶点该沿法向偏移多少，
用来移动已有的点。应用场景：选中裙摆的一圈边（或一段直边），把那条边推成荷叶边。

波形复用 ruffle_math._Wave.pleat：正弦 + 可调峰宽（褶顶占一个周期的比例）。
所以能做出等宽的正弦波，也能做出宽峰窄谷的折裥。

两种位移模式（用户的两个样例）：

- 对称（SYMMETRIC）：v ∈ [-1, 1]，波峰在缝线一侧、波谷在另一侧。
  对应「对称褶」样例（y 在 −0.139..+0.140 之间）。
- 单边（ONESIDE）：只朝一侧推，位移系数 ∈ [0, 1]。
  对应「单边褶」样例（y 在 −0.147..0 之间）。
  公式用 (1 + v)/2 把 [-1,1] 映射到 [0,1]，于是波峰在原位、波谷推出去 A。
  反转（flip）则把推的方向反过来。

坐标约定：调用方传入每个点的 u（沿边的归一化参数）与位移方向，
本模块只负责给出 [−1, 1] 或 [0, 1] 的系数。
"""

import math
from math import pi

from .ruffle_math import _Wave


class WaveParams:
    """波浪化的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'amplitude', 'count', 'peak_width', 'smooth',
        'one_side', 'flip', 'phase',
    )

    def __init__(self):
        self.amplitude = 0.15      # 绝对长度（Blender 单位）
        self.count = 12            # 周期数：整数，一圈/一条边上有几个波
        self.peak_width = 0.5      # 褶顶占一个周期的比例；0.5 = 等宽正弦
        self.smooth = 0.35         # 波形饱满度：越大褶片越宽、峰谷之间越陡
        self.one_side = False      # False = 两侧对称摆；True = 只朝一侧推
        self.flip = False          # 单边时反转推出方向
        self.phase = 0.0           # 相位（度）


def _wave(params):
    return _Wave(max(1, int(params.count)), params.phase, 0.0, None)


def offset_at(u, params):
    """参数 u∈[0,1) 处的位移**系数**（已乘振幅）。

    对称模式：返回 A·v，v∈[−1,1]，所以范围是 [−A, +A]。
    单边模式：返回 A·(1+v)/2，v∈[−1,1]，所以范围是 [0, A]；
              flip 时取反，范围变 [−A, 0]。
    """
    v = _wave(params).pleat(u, params.peak_width, params.smooth)
    a = params.amplitude
    if params.one_side:
        d = a * 0.5 * (1.0 + v)
        return -d if params.flip else d
    # 对称：直接 ±A
    return -a * v if params.flip else a * v


def offsets(n, params, closed):
    """一排 n 个顶点的位移系数列表。

    closed=True（环形闭合边）时按 j/n 采样，首尾自然相接；
    closed=False（一段直线边）时按 j/(n-1) 采样，让两端正好落在 u=0 与 u=1。
    """
    if n <= 0:
        return []
    if closed:
        return [offset_at(j / n, params) for j in range(n)]
    if n == 1:
        return [offset_at(0.0, params)]
    return [offset_at(j / (n - 1), params) for j in range(n)]


def wave_info(params, n, closed):
    """面板上显示的状态：实际周期数、每周期顶点数、是否有提醒。"""
    count = max(1, int(params.count))
    per = n / count if count else 0.0
    notes = []
    if per < 5.0:
        # 每周期少于 5 个点时波形会被采样成折线，峰宽参数几乎看不出效果
        notes.append("每周期只有 {:.1f} 个点，波形偏粗糙（建议 ≥ 5 点，可先细分）".format(per))
    if closed and per < 3.0:
        notes.append("每周期不足 3 个点，环形边会采不出完整波形")
    return {'count': count, 'per_cycle': per, 'notes': notes}
