"""多角星的数学层：挤出 + 倒角，不依赖 bpy，纯计算。

星形轮廓 = 内外半径交替的 2n 个点（外角尖、内角谷）。沿 Z 挤出成柱体，
上下两端各做一圈倒角：轮廓先按 bevel 比例向内收，再抬高 bevel 的高度，
形成一圈斜面。bevel=0 就是纯挤出（平顶平底）。

可选的“角尖抬升”(point_lift) 让每个外角比内角高一点，星形看起来更立体、
像压出来的徽章；0 则是完全平的顶面。

坐标：星形在 XY 平面内，沿 Z 从 -depth/2 到 +depth/2，原点在中心。
"""

import math
from math import sin, cos, pi


class StarParams:
    """多角星的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'points', 'outer_radius', 'inner_ratio', 'depth', 'bevel', 'bevel_segments',
        'point_lift', 'center_bulge', 'twist',
        'scale',
    )

    def __init__(self):
        self.points = 5             # 角数 n
        self.outer_radius = 1.0     # 外角半径
        self.inner_ratio = 0.42     # 内角半径 / 外角半径
        self.depth = 0.22           # 挤出厚度
        self.bevel = 0.18           # 倒角占厚度与半径的比例，0 = 无倒角
        self.bevel_segments = 2     # 倒角的圈数（1 = 一圈斜面，越大越圆）
        self.point_lift = 0.0       # 角尖额外抬高的量，0 = 平顶
        self.center_bulge = 0.0     # 顶面中心隆起的高度；0 = 平顶
        self.twist = 0.0            # 整体绕 Z 旋转（度）

        self.scale = 1.0


def _outline(n, r_out, r_in, twist_deg=0.0):
    """星形轮廓的 2n 个点，逆时针。外角在 0° 起，内角夹在中间。"""
    pts = []
    tw = math.radians(twist_deg)
    for k in range(2 * n):
        # 偶数号是外角、奇数号是内角
        a = tw + pi * k / n
        r = r_out if k % 2 == 0 else r_in
        pts.append((r * cos(a), r * sin(a)))
    return pts


def count_vertices(p):
    """build_star 会生成的顶点数，用来在实时重建前拦住过高的细分。

    圈的构成与 build_star 的 plan 严格对应：
      无倒角            → 底下轮廓、顶上轮廓，共 2 圈
      有倒角            → 底面轮廓 + 下倒角 segs 圈 + 上倒角 segs 圈（末圈即顶面轮廓）
    底面再补 1 个中心点。顶面平顶时补 1 个中心点；中心隆起时多 4 圈穹顶 + 1 个顶点。
    """
    n = max(3, int(p.points))
    b = min(max(p.bevel, 0.0), 0.95)
    segs = max(0, int(p.bevel_segments))
    if b <= 1e-9 or segs <= 0:
        rings = 2
    else:
        # 底面轮廓 + 下倒角 segs 圈 + 上倒角 segs 圈（末圈即顶面轮廓）
        rings = 2 * segs + 1
    total = 2 * n * rings + 1                      # 各圈顶点 + 底面中心点
    if max(0.0, p.center_bulge) > 1e-9:
        total += 2 * n * 3 + 1                     # 穹顶 3 圈 + 中心顶点
    else:
        total += 1                                 # 平顶中心点
    return total


def build_star(p):
    """生成多角星，返回 (verts, faces)。

    分层：底面中心 → 底面轮廓 → 下倒角若干圈 → （竖直侧壁）→ 上倒角若干圈
    → 顶面轮廓 → 顶面中心。bevel=0 时只有底面和顶面两圈，中间是竖直侧壁。
    """
    n = max(3, int(p.points))
    r_out = max(1e-4, p.outer_radius)
    r_in = r_out * min(max(p.inner_ratio, 0.02), 0.98)
    depth = max(1e-4, p.depth)
    b = min(max(p.bevel, 0.0), 0.95)
    segs = max(0, int(p.bevel_segments))

    hz = depth * 0.5
    # 倒角：轮廓内收 bevel 比例、高度占 bevel·depth/2
    inset = b * 0.5          # 轮廓半径最多收掉 50%
    lift = b * hz            # 倒角高度最多吃掉半个厚度
    lift = min(lift, hz * 0.95)

    verts, faces = [], []
    ring_offsets = []        # 每一圈的顶点起始下标

    def add_ring(scale_r, z, lift_points=0.0):
        base = len(verts)
        tw = p.twist
        for k in range(2 * n):
            a = math.radians(tw) + pi * k / n
            r = (r_out if k % 2 == 0 else r_in) * scale_r
            # 角尖抬升：只抬外角
            dz = (lift_points if k % 2 == 0 else 0.0)
            verts.append((r * cos(a), r * sin(a), z + dz))
        ring_offsets.append(base)
        return base

    # 从底往上：底面轮廓 → 下倒角 → 竖直段下沿 → 竖直段上沿 → 上倒角 → 顶面轮廓
    # bevel=0 时不产生倒角圈（否则会与底/顶轮廓完全重合，出现零面积面）。
    plan = []
    if b <= 1e-9 or segs <= 0:
        plan.append((1.0, -hz))
        plan.append((1.0, hz))
    else:
        plan.append((1.0 - inset, -hz))                 # 底面轮廓（已内收）
        for i in range(segs):
            t = (i + 1) / segs
            plan.append((1.0 - inset + inset * t, -hz + lift * t))
        # 下倒角的顶边正好落在 z = -hz + b·hz；上倒角的底边在 z = hz - b·hz。
        # 两者之间只有在 b<1 时才有一段竖直壁，但那一圈由**上倒角的起始圈**兼任
        # （它的 scale=1、z=hz−lift，正是竖直壁的顶端），所以这里不再补圈。
        for i in range(segs):
            t = (i + 1) / segs
            plan.append((1.0 - inset * t, hz - lift + lift * t))

    for scale_r, z in plan:
        add_ring(scale_r, z)

    # 侧面：相邻两圈之间铺四边形
    for a, b_ in zip(ring_offsets, ring_offsets[1:]):
        m = 2 * n
        for k in range(m):
            k2 = (k + 1) % m
            faces.append((a + k, a + k2, b_ + k2, b_ + k))

    # 顶面与底面：底面总是平的，补一个中心点扇形封住。
    bottom_ring = ring_offsets[0]
    m = 2 * n
    cb = len(verts)
    verts.append((0.0, 0.0, -hz))
    for k in range(m):
        k2 = (k + 1) % m
        faces.append((cb, bottom_ring + k2, bottom_ring + k))     # 朝下

    # 顶面：中心隆起时做成穹顶（几圈向心收缩 + 抬高），否则平顶扇形封口。
    # 穹顶的高度按 cos 曲线从边缘 0 升到中心 bulge，收缩按 sin 曲线，
    # 所以轮廓是圆润的半球感，而不是一个尖锥。
    top_ring = ring_offsets[-1]
    bulge = max(0.0, p.center_bulge)
    if bulge <= 1e-9:
        ct = len(verts)
        verts.append((0.0, 0.0, hz))
        for k in range(m):
            k2 = (k + 1) % m
            faces.append((ct, top_ring + k, top_ring + k2))       # 朝上
    else:
        # 穹顶分几圈收敛，但**最后一圈不能收到 0 半径**：那样所有顶点重合、
        # 生成一堆零面积四边形。留最后一圈有半径，再用扇形封到中心点。
        dome_segs = 4
        prev = top_ring
        for i in range(1, dome_segs):        # 注意是 dome_segs（少一圈）
            t = i / dome_segs
            shr = cos(t * pi * 0.5)          # 1 → 约 0.38，不到 0
            lift = bulge * sin(t * pi * 0.5)
            base = len(verts)
            for k in range(m):
                px, py = verts[top_ring + k][0], verts[top_ring + k][1]
                verts.append((px * shr, py * shr, hz + lift))
            for k in range(m):
                k2 = (k + 1) % m
                faces.append((prev + k, prev + k2, base + k2, base + k))
            prev = base
        # 最后一圈的顶点仍在半径上，扇形封到中心点
        ct = len(verts)
        verts.append((0.0, 0.0, hz + bulge))
        for k in range(m):
            k2 = (k + 1) % m
            faces.append((ct, prev + k, prev + k2))

    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in v) for v in verts]
    return verts, faces
