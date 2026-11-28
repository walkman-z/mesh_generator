"""边界褶边的数学层：任意闭合环上的焊接式褶边，不依赖 bpy，纯计算。

与 ruffle_math（整条裙子）共用波浪规则：大波与小波都沿**褶边面法向**（里外鼓），
小波只落在第 2 级起的环上。波形用 ruffle_math._Wave.pleat：褶顶与褶谷是同一个
半正弦凸起（形状相同），peak_width 控制两者占的切向比例，crease_smooth 控制
平台宽窄与折痕利度。

区别在于环从哪来：

- 裙子的环是水平圆 CircleLoop，缝线角继承裙身；
- 这里的环是任意边界循环边 BoundaryLoop：
  * 环上参数按弧长均匀分布（点距不均时波浪依然均匀铺开）；
  * 轮廓在 (H, O) 基里累积：H = T̂×N̂ 是切平面内、垂直于边界、指向网格外的
    生长方向，O = H×T̂ 是外向方向（竖直裙壁上就是水平径向）；外张角 0 时沿 H
    （原面延续），到自由边弯向 O（flare_edge=90 时完全水平外张）；
  * 波浪只加在**环平面内**的外向 P 上（P = O 去掉沿环轴的分量）：褶严格在缝线
    所在平面里一进一出，每环的高度完全不变。直接沿曲面法向 O 位移不行——锥形
    裙壁的法向是斜的，会带上垂直分量，褶就上下抖了；缩放 H 方向的分量同样会。
  * 首圈顶点直接焊在环顶点上（seam_indices 引用原网格顶点，不产生新顶点）。
"""

import math
from math import sin, cos, pi, radians

from .ruffle_math import (_Wave, _quad_band, _transition_band, TRANSITION_QUAD,
                           TRANSITION_TRI)


class FrillParams:
    """边界褶边的参数集合（纯数据，与算子属性一一对应）。"""

    __slots__ = (
        'ruffle_width', 'flare_edge',                    # 褶边
        'levels', 'rows_per_level', 'row_bias', 'transition',
        'waves_big', 'amp_big', 'phase_big', 'big_power', 'peak_width',   # 波浪
        'crease_smooth',
        'waves_small', 'amp_small', 'phase_small',
        'jitter', 'seed',
        'smooth_shade',
    )

    def __init__(self):
        self.ruffle_width = 0.55     # 褶边宽度（缝线到自由边的展开长度）
        self.flare_edge = 90.0       # 自由边外张角（度）；缝线处固定沿原面方向（60 贴近下垂，120 外翻更强）
        self.levels = 2              # 细分级数
        self.rows_per_level = 3      # 每级行数
        self.row_bias = 1.2          # 行距偏向缝线
        self.transition = TRANSITION_QUAD

        self.waves_big = 12          # 大周期：一圈的褶片数
        # 褶深：峰到谷的径向差，按褶边宽度的比例（0.85 → 峰谷差约 0.47 倍宽）。
        # 只在环平面内里外摆动，高度完全不变。
        self.amp_big = 0.85
        self.phase_big = 0.0
        # 褶深沿宽度方向的增长指数：1 = 从缝线起均匀加深（褶缝从缝线一路
        # 敞到自由边）；越大褶缝越集中在外缘，缝线附近越平。
        self.big_power = 1.0
        # 褶顶占的切向比例（占空比）：0.5 = 褶片与缝等宽；越大褶片越宽、缝越窄。
        self.peak_width = 0.65
        # 褶片饱满度：越大褶片越宽越饱满、片间折痕越清楚；
        # 越小越接近柔和正弦（褶片连绵、圆滑）。默认 0.35。
        self.crease_smooth = 0.35
        self.waves_small = 0         # 小周期：一圈的细褶数，0 表示不加（默认关闭）
        self.amp_small = 0.04
        self.phase_small = 0.0
        self.jitter = 0.0
        self.seed = 0

        self.smooth_shade = True


class BoundaryLoop:
    """任意闭合边界环的采样器。

    points / tangents / drops：环顶点位置、沿环的正向切向、生长方向（单位向量）。
    生长方向 H 是切平面内垂直于边界、指向网格外的方向；另一轴 O = H×T̂ 就是
    原面的法向，褶边的里外起伏加在 O 上。
    弧长参数化：u = 累积弧长比例。sample(u) 返回 (S, T, H) 与 CircleLoop 相同；
    sample_at(j) 返回第 j 个环顶点的 (S, T, H)，焊接首圈时用。
    """

    def __init__(self, points, tangents, drops):
        self.points = points
        self.tangents = tangents
        self.drops = drops
        n = len(points)
        lengths = [math.dist(points[j], points[(j + 1) % n]) for j in range(n)]
        total = sum(lengths) or 1.0
        self._cum = [0.0] * n        # 环顶点 j 的累积弧长比例（0..1）
        acc = 0.0
        for j in range(n):
            self._cum[j] = acc / total
            acc += lengths[j]
        self._n = n
        # 环所在平面的法轴（Newell 法）：用来把褶的位移限制在**环平面内**，
        # 不让它顺着曲面法向上下跑。
        ax = ay = az = 0.0
        for j in range(n):
            x0, y0, z0 = points[j]
            x1, y1, z1 = points[(j + 1) % n]
            ax += (y0 - y1) * (z0 + z1)
            ay += (z0 - z1) * (x0 + x1)
            az += (x0 - x1) * (y0 + y1)
        self.axis = _normalize((ax, ay, az))

    def __len__(self):
        return self._n

    def sample_at(self, j):
        return self.points[j], self.tangents[j], self.drops[j]

    def sample(self, u):
        u = u % 1.0
        n, cum = self._n, self._cum
        # 找 u 所在段：cum[j] <= u < cum[j+1]（末段闭合回 0）
        j = 0
        hi = n - 1
        while j < hi:
            mid = (j + hi + 1) // 2
            if cum[mid] <= u:
                j = mid
            else:
                hi = mid - 1
        span = (cum[(j + 1) % n] - cum[j]) % 1.0
        t = 0.0 if span <= 0.0 else (u - cum[j]) / span
        p0, p1 = self.points[j], self.points[(j + 1) % n]
        t0, t1 = self.tangents[j], self.tangents[(j + 1) % n]
        h0, h1 = self.drops[j], self.drops[(j + 1) % n]
        mix = lambda a, b: tuple(a[k] + (b[k] - a[k]) * t for k in range(3))
        # 插值后的 t、h 必须重新归一化：两个单位向量线性插值后模长小于 1
        # （圆上相邻切向差半个步长时 |t|≈0.983），不归一化的话 o = h×t 也跟着
        # 变短，褶的振幅会被逐点缩小几百分点，形状也歪。
        th = _normalize(mix(t0, t1))
        hh = mix(h0, h1)
        # h 对 t 正交化再归一化：保证 (t, h) 是正交基，o = h×t 才是严格的单位外向
        dot = hh[0] * th[0] + hh[1] * th[1] + hh[2] * th[2]
        return mix(p0, p1), th, _normalize(tuple(hh[k] - dot * th[k] for k in range(3)))


def _normalize(v):
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if length < 1e-12:
        return (0.0, 0.0, -1.0)
    return (v[0] / length, v[1] / length, v[2] / length)


def loop_frames(points, face_normals, smooth_passes=3):
    """从环顶点位置与相邻面法向算出采样器需要的切向和垂坠方向。

    points：环顶点坐标（有序）。face_normals：每个环顶点相邻面的法向列表
    （边界边只有一侧有面；多面共享顶点时全给出）。
    返回 (tangents, drops)：
    - tangents[j]：沿环正向的单位切向（相邻环点方向，中心差分平滑）；
    - drops[j]：垂坠方向 = 面法向与切向都垂直的那个方向（±T̂×N̂），
      全环统一取向：先按“与 -Z 点积之和更大”选定整体正负，再沿环平滑去抖。
      （不能逐点按 z 分量判向：法向在环上翻转时逐点选择会让方向抖动。）
    """
    n = len(points)
    tangents, normals_avg = [], []
    for j in range(n):
        prev_p, next_p = points[j - 1], points[(j + 1) % n]
        tangents.append(_normalize(tuple(next_p[k] - prev_p[k] for k in range(3))))
        faces = face_normals[j]
        if faces:
            normals_avg.append(_normalize(tuple(sum(fx[k] for fx in faces) / len(faces)
                                                for k in range(3))))
        else:
            normals_avg.append((0.0, 0.0, 1.0))

    # 垂坠候选：T̂ × N̂（与切向、法向都垂直）
    drops = []
    for j in range(n):
        t, nrm = tangents[j], normals_avg[j]
        drops.append((t[1] * nrm[2] - t[2] * nrm[1],
                      t[2] * nrm[0] - t[0] * nrm[2],
                      t[0] * nrm[1] - t[1] * nrm[0]))
    # 全环统一取向：褶边往“离开物体”的方向长。用环质心判——每个环顶点相对
    # 质心的方向近似“从物体指向外”，与 D 的点积之和为正的那个整体取向胜出。
    # （水平环、法向朝 Z 时 D 落在 XY 平面内，按 z 分量判会退化，质心判据仍然成立。）
    centroid = [sum(p[k] for p in points) / n for k in range(3)]
    outward = sum((points[j][k] - centroid[k]) * drops[j][k]
                  for j in range(n) for k in range(3))
    if outward < 0.0:
        drops = [(-d[0], -d[1], -d[2]) for d in drops]
    for _ in range(smooth_passes):
        smoothed = []
        for j in range(n):
            a, b, c = drops[j - 1], drops[j], drops[(j + 1) % n]
            smoothed.append(_normalize(tuple(a[k] * 0.25 + b[k] * 0.5 + c[k] * 0.25
                                             for k in range(3))))
        drops = smoothed
    return tangents, drops


def _weld_band(faces, seam, lower, n, style):
    """把环顶点（seam）与第一行新顶点（lower 起 2n 个）焊起来。

    环点 j 与第一行的 2j 同相位（2:1 过渡）。这个带和普通过渡带的难点不同：
    上一行是**环顶点自己的索引**（从原网格来），不能新建、不能挪位置，
    所以下面按 seam 的下标引用，而不是按行编号。

    绕向与 _transition_band 一致：每条环边都由褶边这一侧按**反向**走
    （原网格面走 c→c1，这里走 c1→c），焊死后两个面才同向。
    """
    m = 2 * n
    if style == TRANSITION_QUAD and n % 2 == 0:
        # 每 2 个环点用 3 个四边形盖住：拱石形 + 梯形 + 下一个拱石形。
        # 细环顶点 a=4q 与环点 2q 同相位，所以 f(0) 正落在 c0 下方。
        for q in range(n // 2):
            c0 = seam[2 * q]
            c1 = seam[2 * q + 1]
            c2 = seam[(2 * q + 2) % n]
            a = 4 * q
            def f(i, a=a):
                return lower + (a + i) % m
            faces.append((c0, f(-1), f(0), f(1)))
            faces.append((c0, f(1), f(2), c1))
            faces.append((c1, f(2), f(3), c2))
        return
    # 环点数是奇数时全四边做不出来（2:1 过渡要两两配对），退回三角 + 四边
    for j in range(n):
        j2 = (j + 1) % n
        c, c1 = seam[j], seam[j2]
        f0, f1 = lower + 2 * j, lower + 2 * j + 1
        f2 = lower + (2 * j + 2) % m
        faces.append((c, f0, f1))
        faces.append((c, f1, f2, c1))


def build_frill(loop, p, seam_indices, vertex_base, rng, info):
    """从环上长出一条焊接式褶边。

    loop：BoundaryLoop。seam_indices[j]：环顶点 j 在最终网格里的顶点索引。
    vertex_base：新增顶点编号的起始值（= 生成时网格顶点数）。
    返回 (new_verts, faces)：new_verts 只含褶边自己新增的顶点（编号从
    vertex_base 起），faces 引用 seam_indices 和这些新顶点。

    波浪规则与 ruffle_math._add_frill 相同；缝线处外张角固定为 0
    （沿原面的垂坠方向），这是“焊接在原网格上”的直接好处。
    """
    n0 = len(loop)
    levels = max(1, int(p.levels))
    per_level = max(1, int(p.rows_per_level))
    total = levels * per_level

    big = _Wave(max(1, min(int(p.waves_big), n0)), p.phase_big, p.jitter, rng)
    small_count = min(max(0, int(p.waves_small)), 2 * n0)
    small = (_Wave(small_count, p.phase_small, p.jitter, rng) if small_count > 0 else None)
    if info is not None:
        info['waves_big'] = big.count
        info['waves_small'] = small.count if small else 0
        # 全四边要求环点数为偶数（2:1 过渡带要两两配对）；奇数时只能退回三角带
        info['quad_ok'] = (n0 % 2 == 0)

    beta1 = radians(p.flare_edge)   # beta0 = 0：缝线处沿原面方向
    new_verts, faces = [], []
    # 首圈就是环顶点本身（seam_indices，不新增顶点）；从第二圈起按级别翻倍放新顶点。
    # rows[k] 是第 k 行的顶点在 faces 里的“编号起点”：k=0 时是 seam_indices 的
    # 虚拟起点（faces 直接引用 seam_indices[i]），k>=1 时是 vertex_base + 已新增数。
    row_base = [None] * (total + 1)
    row_base[0] = 0                # 占位：首圈用 seam_indices[i]
    row_count = [n0] * (total + 1)
    row_count[0] = n0
    q_h = q_o = 0.0
    v_prev = 0.0
    v_small = (per_level / total) ** p.row_bias

    for k in range(1, total + 1):
        v = (k / total) ** p.row_bias
        level = (k - 1) // per_level + 1
        n = n0 << level

        beta_mid = beta1 * (v_prev + v) * 0.5
        step = p.ruffle_width * (v - v_prev)
        q_h += step * cos(beta_mid)
        q_o += step * sin(beta_mid)
        cb = cos(beta1 * v)
        sb = sin(beta1 * v)

        a_big = 0.5 * p.amp_big * p.ruffle_width * (v ** p.big_power)
        a_small = (0.5 * p.amp_small * p.ruffle_width * (v - v_small) / (1.0 - v_small)
                   if small and level >= 2 else 0.0)

        row_base[k] = vertex_base + len(new_verts)
        row_count[k] = n
        axis = loop.axis
        for j in range(n):
            s, t, h = loop.sample(j / n)
            o = (h[1] * t[2] - h[2] * t[1],
                 h[2] * t[0] - h[0] * t[2],
                 h[0] * t[1] - h[1] * t[0])
            # 折裥的位移方向 P：把外向 o 投影到**环平面内**。锥形裙壁的法向是斜的，
            # 直接沿 o 位移会带上垂直分量——褶就上下抖了（用户报的“波动方向不对”）。
            # 投影掉沿环轴的分量后，褶严格在缝线所在的平面里一进一出；
            # 手作样例正是这样：外环半径 1.08..1.47，z 只有 0.018 的起伏。
            dot_o = o[0] * axis[0] + o[1] * axis[1] + o[2] * axis[2]
            pdir = _normalize((o[0] - dot_o * axis[0],
                               o[1] - dot_o * axis[1],
                               o[2] - dot_o * axis[2]))
            # 褶只在 P 上加偏移，q_h 一个字都不动（q_h 是沿生长方向的累计量，
            # 缩放它会把褶谷抬起/落下，同样变成上下抖动）。
            d = a_big * big.pleat(j / n, p.peak_width, p.crease_smooth)
            if small:
                d += a_small * small.pleat(j / n, p.peak_width, p.crease_smooth)
            kh = q_h
            ko = q_o
            new_verts.append((s[0] + kh * h[0] + ko * o[0] + d * pdir[0],
                              s[1] + kh * h[1] + ko * o[1] + d * pdir[1],
                              s[2] + kh * h[2] + ko * o[2] + d * pdir[2]))

        # 行与行之间的面：上一行（k-1）的顶点编号解包
        prev_base_k, prev_n = row_base[k - 1], row_count[k - 1]
        if k == 1:
            # 焊接带：上一行是环顶点（任意索引，用 seam_indices），本行是新增的第一圈
            _weld_band(faces, seam_indices, row_base[1], prev_n, p.transition)
        elif n == prev_n:
            _quad_band(faces, prev_base_k, row_base[k], n)
        else:
            _transition_band(faces, prev_base_k, row_base[k], prev_n, p.transition)
        v_prev = v

    return new_verts, faces


def wave_limits(n_loop):
    """（大周期上限，小周期上限）：环点数与其 2 倍。"""
    return n_loop, 2 * n_loop


def count_new_vertices(p, n_loop):
    """build_frill 会新增的顶点数（不含环顶点），用来在重挂前拦住过高的细分。

    首圈直接焊在环顶点上不新增；第 k 行（k>=1）的环点数是 n_loop·2^level。
    """
    levels = max(1, int(p.levels))
    per_level = max(1, int(p.rows_per_level))
    total = 0
    for k in range(1, levels * per_level + 1):
        level = (k - 1) // per_level + 1
        total += n_loop << level
    return total
