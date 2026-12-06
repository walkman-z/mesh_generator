"""南瓜的数学层：瓣状球体 + 顶部凹陷 + 瓜蒂 + 可选瓜棱，不依赖 bpy。

几何做法（和真实南瓜的形状来源一致）：

1. **主体是旋转体**：母线是椭圆弧，从顶部（z = +H/2）到底部（z = -H/2）；
2. **瓣（lobe）**：沿环向按 `lobes` 数分瓣，每瓣的半径按余弦起伏 ——
   瓣的中央最鼓、瓣与瓣之间的沟最凹，这就是南瓜的分瓣；
3. **顶部凹陷**：越靠顶部，母线往里收得越深，形成南瓜顶上的那个坑；
4. **瓜蒂**：顶部一根渐细的柱，可带弯曲和分叉感（用锥形 + 倾斜）。

坐标：南瓜中心在原点，赤道在 XY 平面，瓜蒂沿 +Z。
"""

import math
from math import sin, cos, pi


class PumpkinParams:
    """南瓜的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'radius', 'height', 'lobes', 'lobe_depth', 'lobe_twist',
        'top_dip', 'bottom_dip', 'belly',
        'stem_radius', 'stem_length', 'stem_bend', 'show_stem',
        'stem_flare',
        'segments', 'rings',
        'scale',
    )

    def __init__(self):
        self.radius = 1.0         # 赤道半径
        self.height = 1.35        # 总高（不含瓜蒂）
        self.lobes = 10           # 瓣数
        self.lobe_depth = 0.16    # 瓣的沟有多深（占半径比例）
        self.lobe_twist = 0.0     # 瓣的螺旋扭曲（度）

        self.top_dip = 0.30       # 顶部凹陷深度（占半径比例）
        self.bottom_dip = 0.10    # 底部凹陷深度
        self.belly = 0.55         # 腹部饱满度：0 = 扁，1 = 很圆

        self.stem_radius = 0.075  # 瓜蒂根部半径
        self.stem_length = 0.42   # 瓜蒂长度
        self.stem_bend = 0.18     # 瓜蒂弯曲程度
        self.stem_flare = 0.35    # 瓜蒂根部外扩（与瓜顶的过渡）
        self.show_stem = True

        self.segments = 96        # 环向分段（每瓣至少要够多）
        self.rings = 48           # 纵向分段
        self.scale = 1.0


def count_vertices(p):
    """build_pumpkin 会生成的顶点数。"""
    n_lobes = max(3, int(p.lobes))
    seg = max(8, int(p.segments), n_lobes * 16)
    rings = max(4, int(p.rings))
    # 本体：rings-1 圈 + 上下两个极点
    total = (rings - 1) * seg + 2
    if p.show_stem:
        stem_seg = max(6, seg // 3)
        total += 4 * stem_seg + 2           # 瓜蒂：4 圈 + 两端中心
    return total


def _profile(t, p):
    """母线上参数 t（0 = 底, 1 = 顶）处的 (半径系数, z)。

    椭圆弧：sin/cos 给出饱满的瓜形；belly 控制赤道的鼓度。
    """
    a = t * pi
    # 纵向：从 -H/2 到 +H/2
    z = -p.height * 0.5 * cos(a)
    # 径向：sin 给出椭圆剖面；belly 越大赤道越鼓
    e = 1.0 + (1.0 - p.belly) * 0.8
    r = sin(a) ** e
    return r, z


def _lobe_scale(theta, p):
    """环向的瓣形：瓣中央 = 1，沟里 = 1 - lobe_depth。

    用 `cos(2π·n·θ)` 的**平滑**版本：`(1+cos)/2` 升到一个小次幂，
    让瓣中间更鼓、沟更窄，但整条曲线处处可导 ——
    用 `|cos|^0.7` 那种会在沟底产生尖棱（渲染出来就是一条折痕）。
    """
    n = max(3, int(p.lobes))
    c = 0.5 * (1.0 + cos(n * theta))      # 0..1，沟里 = 0，瓣中 = 1
    # 平滑地做出“瓣鼓、沟窄”：用 smoothstep 的反向
    bump = c * c * (3.0 - 2.0 * c)        # smoothstep，两端导数 0
    return 1.0 - p.lobe_depth * (1.0 - bump)


def build_pumpkin(p):
    """生成南瓜，返回 (verts, faces)。"""
    # 每瓣至少要 10 段：扭转时瓣的相位随高度变化，采样太稀会出现折痕
    n_lobes = max(3, int(p.lobes))
    seg = max(8, int(p.segments), n_lobes * 16)
    rings = max(4, int(p.rings))
    R = max(1e-4, p.radius)
    verts, faces = [], []

    def point(t, j):
        """母线参数 t、环向索引 j 处的点。

        扭瓣的做法：**点的方位角**随高度旋转，而瓣形由“转过去的方位角”决定 ——
        这样整条瓣是平滑的螺旋，不会在瓣沟处产生折痕。
        """
        theta = 2.0 * pi * j / seg
        # 方位角随高度旋转（这才是扭瓣）
        th = theta + math.radians(p.lobe_twist) * t
        r0, z = _profile(t, p)
        # 瓣形用**旋转后的方位角**算，于是瓣沟跟着一起转
        r = R * r0 * _lobe_scale(th, p)

        # 顶部 / 底部凹陷：靠近极点时往里收
        if t > 0.62:
            w = (t - 0.62) / 0.38
            r -= R * p.top_dip * (w ** 1.8)
            z -= p.height * 0.5 * 0.22 * (w ** 2.4)
        elif t < 0.28:
            w = (0.28 - t) / 0.28
            r -= R * p.bottom_dip * (w ** 2.2)
            z += p.height * 0.5 * 0.06 * (w ** 3)

        return (r * cos(th), r * sin(th), z)

    # ---------- 本体 ----------
    # 上下极点各一个顶点，中间 rings-1 圈
    bottom = len(verts)
    verts.append((0.0, 0.0, -p.height * 0.5 + p.height * 0.5 * 0.06))
    ring_base = []
    for ri in range(1, rings):
        t = ri / rings
        base = len(verts)
        ring_base.append(base)
        for j in range(seg):
            verts.append(point(t, j))
    top = len(verts)
    verts.append((0.0, 0.0, p.height * 0.5 - p.height * 0.5 * 0.22))

    # 底极点 → 第一圈
    first = ring_base[0]
    for j in range(seg):
        j2 = (j + 1) % seg
        faces.append((bottom, first + j2, first + j))
    # 圈与圈之间
    for ri in range(len(ring_base) - 1):
        a0, b0 = ring_base[ri], ring_base[ri + 1]
        for j in range(seg):
            j2 = (j + 1) % seg
            faces.append((a0 + j, a0 + j2, b0 + j2, b0 + j))
    # 最后一圈 → 顶极点
    last = ring_base[-1]
    for j in range(seg):
        j2 = (j + 1) % seg
        faces.append((top, last + j, last + j2))

    # ---------- 瓜蒂 ----------
    if p.show_stem:
        sseg = max(6, seg // 3)
        srings = 4
        sr = max(1e-4, p.stem_radius)
        sl = max(1e-4, p.stem_length)
        z0 = p.height * 0.5 - p.height * 0.5 * 0.22   # 从顶极点起
        stem_base = len(verts)
        for k in range(srings):
            f = k / (srings - 1)
            # 越往上越细，根部外扩
            rad = sr * (1.0 + p.stem_flare * (1.0 - f) ** 2) * (1.0 - 0.45 * f)
            # 弯曲：沿 +X 偏移
            bx = p.stem_bend * (f ** 2)
            z = z0 + sl * f
            for j in range(sseg):
                th = 2.0 * pi * j / sseg
                verts.append((bx + rad * cos(th), rad * sin(th), z))
        # 瓜蒂侧壁
        for k in range(srings - 1):
            a0 = stem_base + k * sseg
            b0 = stem_base + (k + 1) * sseg
            for j in range(sseg):
                j2 = (j + 1) % sseg
                faces.append((a0 + j, a0 + j2, b0 + j2, b0 + j))
        # 瓜蒂顶端封口
        st = len(verts)
        verts.append((p.stem_bend, 0.0, z0 + sl))
        last_ring = stem_base + (srings - 1) * sseg
        for j in range(sseg):
            j2 = (j + 1) % sseg
            faces.append((st, last_ring + j, last_ring + j2))
        # 瓜蒂底端封口
        sb = len(verts)
        verts.append((0.0, 0.0, z0))
        for j in range(sseg):
            j2 = (j + 1) % sseg
            faces.append((sb, stem_base + j2, stem_base + j))

    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in v) for v in verts]
    return verts, faces
