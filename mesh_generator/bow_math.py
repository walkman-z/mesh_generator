"""蝴蝶结的数学层：二次元装饰蝴蝶结（扁平双环 + 中心结 + 两条短飘带），不依赖 bpy。

常见于发饰、裙摆、领口、礼盒上的那种装饰结。结构：

    ╱▔▔▔╲___╱▔▔▔╲
   │     │◆│     │      ◆ = 中心结
    ╲___╱   ╲___╱
        ╲     ╱          ← 两条短飘带
         ╲   ╱

每个环是一片**实心扁片**（不是空心筒）：

- 环的平面轮廓是一个“水滴/心形瓣”：从结的根部向外张开、远端饱满、
  再收回到结的另一侧；外缘比内缘更圆。
- 环有厚度，上下两面略微鼓起（厚度中心的 z 比边缘略高），像布料有体积。
- 环面沿 X 方向向外、向上倾斜一点，做出两翼张开的立体感。

坐标：原点在中心结中心，X 向右、Y 向前、Z 向上。
两个环朝 ±X 展开，环的“宽”沿 Y，“张角”是环面绕 Z 外旋的角度。
"""

import math
from math import sin, cos, pi, radians


def _norm(v):
    L = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if L < 1e-12:
        return (0.0, 0.0, 1.0)
    return (v[0] / L, v[1] / L, v[2] / L)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


class BowParams:
    """蝴蝶结的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'loop_length', 'loop_width', 'loop_spread', 'loop_round', 'loop_neck',
        'loop_lift', 'loop_curl', 'loop_stand', 'petal_top',
        'thickness', 'crown',
        'tail_length', 'tail_width', 'tail_spread', 'tail_notch', 'tail_curl',
        'knot_width', 'knot_height', 'knot_depth',
        'segments', 'rings',
        'scale',
    )

    def __init__(self):
        # --- 环（扁平瓣）---
        self.loop_length = 0.85     # 环向外伸出的长度
        self.loop_width = 0.50      # 环在 Y 方向的最大半宽（瓣有多“胖”）
        self.loop_spread = 12.0     # 环面绕 Z 向外张开的角度（度）
        self.loop_round = 0.62      # 瓣的饱满度：1 = 很圆，0.3 = 细长
        self.loop_neck = 0.30       # 环根部在结处的收窄（0 = 完全不收）
        self.loop_lift = 0.16       # 环远端向上抬起的量
        self.loop_curl = 0.22       # 环面的弧度：0 = 平坦，越大越像卷起的布
        self.loop_stand = 18.0      # 环面立起的角度（度）：两翼向上翘的程度
        self.petal_top = 0.78       # 瓣上侧相对下侧的宽度比；<1 时上缘更平

        # --- 布面 ---
        self.thickness = 0.045      # 环的厚度
        self.crown = 0.35           # 厚度方向鼓起：0 = 平板，1 = 很鼓

        # --- 飘带 ---
        self.tail_length = 0.45     # 飘带长度；0 表示不做
        self.tail_width = 0.26      # 飘带宽度
        self.tail_spread = 26.0     # 两条飘带向外分开的角度（度）
        self.tail_notch = 0.45      # 末端 V 形剪口深度（0 = 平口）
        self.tail_curl = 0.18       # 飘带向前卷起的量

        # --- 中心结 ---
        self.knot_width = 0.20
        self.knot_height = 0.24
        self.knot_depth = 0.20

        # --- 细分 ---
        self.segments = 32          # 环轮廓沿周向的段数
        self.rings = 4              # 瓣从根部到边缘的圈数（径向细分）

        self.scale = 1.0


def _petal_outline(p, side, n_seg, n_ring):
    """一个环的平面轮廓（参数坐标 a, b）。

    二次元装饰蝴蝶结的瓣不是正圆，而是**上缘略平、下缘更圆**的水滴形：
    上侧（+b）张得窄一些、靠外的地方收得早，下侧（-b）更饱满。
    这样两个瓣合起来才像蝴蝶翅膀，而不是两个圆盘。

        a = 0.5·(1 − cos θ)          0（结处）→ 1（最远）
        b = sin θ · w(a) · side_fix  侧向宽度
        side_fix：上侧（b>0）乘 petal_top，下侧乘 1

    所有点 a >= 0，所以根部自然收成尖，不会绕成一圈。
    """
    rows = []
    for ri in range(n_ring + 1):
        t = ri / n_ring
        row = []
        for k in range(n_seg):
            th = 2.0 * pi * k / n_seg
            a = 0.5 * (1.0 - cos(th))
            b = sin(th)
            # 上侧压扁：让瓣的上缘更平
            if b > 0.0:
                b *= p.petal_top
            # 宽度沿 a 的分布：用 loop_round 把最宽处推向远端
            b *= (0.35 + 0.65 * (a ** p.loop_round))
            row.append((a * t, b * t))
        rows.append(row)
    return rows


def _ribbon_surface(p, verts, faces, rows, side, n_seg, n_ring):
    """把参数网格 rows 变成有厚度的双层曲面（上下两面 + 外缘封口）。

    厚度方向沿 Z，并按 crown 让中心略鼓（上下两面各自向外凸）。
    """
    tw = radians(p.loop_spread)
    base = len(verts)
    half_t = p.thickness * 0.5

    # 先算所有参数点的三维位置（中面）
    mid = []
    for ri, row in enumerate(rows):
        t = ri / n_ring
        line = []
        for (a, b) in row:
            # a 沿 X 伸出、b 沿 Y 展开
            x = side * a * p.loop_length
            y = b * p.loop_width
            # 环面向上翘：越靠外抬得越高（这是二次元蝴蝶结的“两翼”感）
            z = p.loop_lift * (t ** 1.2)
            # 环面弧度：外缘略向下卷
            z -= p.loop_curl * (t ** 2) * 0.35
            # 绕 Z 外张
            xr = x * cos(tw) - y * sin(tw)
            yr = x * sin(tw) + y * cos(tw)
            # 绕 Y 轴把瓣“立起来”：以结为轴，外端向上抬、同时前后收一点，
            # 让环面从水平变成斜向上张开的翼面。
            rise = radians(p.loop_stand)
            xr2 = xr * cos(rise)
            z2 = z + xr * sin(rise)
            line.append((xr2, yr, z2))
        mid.append(line)

    # 厚度：中心鼓、边缘薄
    def half_at(t):
        bulge = 1.0 + p.crown * (1.0 - t) * (1.0 - t)
        return half_t * bulge

    # 上表面
    top_base = len(verts)
    for ri, row in enumerate(mid):
        t = ri / n_ring
        h = half_at(t)
        for (x, y, z) in row:
            verts.append((x, y, z + h))
    # 下表面
    bot_base = len(verts)
    for ri, row in enumerate(mid):
        t = ri / n_ring
        h = half_at(t)
        for (x, y, z) in row:
            verts.append((x, y, z - h))

    m = n_seg
    # 上下表面的面片（中间可能有退化的一圈，跳过零面积的）
    for surf in (top_base, bot_base):
        flip = (surf == bot_base)
        for ri in range(n_ring):
            for k in range(m):
                k2 = (k + 1) % m
                a0 = surf + ri * m + k
                a1 = surf + ri * m + k2
                b0 = surf + (ri + 1) * m + k
                b1 = surf + (ri + 1) * m + k2
                f = (a0, a1, b1, b0)
                faces.append(f[::-1] if flip else f)
    # 外缘封口：最外圈上下两面之间
    outer = n_ring * m
    for k in range(m):
        k2 = (k + 1) % m
        a0 = top_base + outer + k
        a1 = top_base + outer + k2
        b0 = bot_base + outer + k
        b1 = bot_base + outer + k2
        faces.append((a0, a1, b1, b0))


def _tail_mesh(p, verts, faces, side, n_ring):
    """一条飘带：有厚度的扁带，从结下方垂下、向外分开，末端可剪 V 口。

    带面朝前（法向沿 Y），宽度沿 X —— 正面看是完整一片带子，不是侧着的窄边。
    side 决定向左还是向右分开。
    """
    tw = radians(p.tail_spread) * side
    half_t = p.thickness * 0.4
    n_len = max(3, n_ring * 2)             # 沿长度方向的行数
    rows = []
    for ri in range(n_len + 1):
        t = ri / n_len
        z = -p.tail_length * t
        y0 = p.tail_curl * (t ** 2)        # 向前卷起
        w = p.tail_width * 0.5
        # 末端 V 口：两条侧边向中缝收
        notch = p.tail_notch * (t ** 3)
        row = []
        for k in range(2):
            u = -1.0 if k == 0 else 1.0
            x = u * w * (1.0 - notch * 0.55)
            xr = x * cos(tw) - z * sin(tw) * 0.0
            yr = x * sin(tw) + y0
            row.append((xr, yr, z))
        rows.append(row)

    top, bot = [], []
    for row in rows:
        top.append([(x, y, z + half_t) for (x, y, z) in row])
        bot.append([(x, y, z - half_t) for (x, y, z) in row])

    def emit(rowsv, flip):
        b = len(verts)
        for row in rowsv:
            verts.extend(row)
        for ri in range(len(rowsv) - 1):
            a0 = b + ri * 2
            a1 = b + ri * 2 + 1
            b0 = b + (ri + 1) * 2
            b1 = b + (ri + 1) * 2 + 1
            f = (a0, a1, b1, b0)
            faces.append(f[::-1] if flip else f)
        return b

    tb = emit(top, False)
    bb = emit(bot, True)
    n = len(rows) - 1
    for ri in range(n):
        # 左侧边
        faces.append((tb + ri * 2, tb + (ri + 1) * 2,
                      bb + (ri + 1) * 2, bb + ri * 2))
        # 右侧边
        faces.append((tb + ri * 2 + 1, bb + ri * 2 + 1,
                      bb + (ri + 1) * 2 + 1, tb + (ri + 1) * 2 + 1))
    # 顶端封口 / 末端封口
    faces.append((tb, bb, bb + 1, tb + 1))
    e = n * 2
    faces.append((tb + e, tb + e + 1, bb + e + 1, bb + e))


def _knot_mesh(p, verts, faces):
    """中心结：一个圆角长方体。"""
    hx, hy, hz = p.knot_width * 0.5, p.knot_depth * 0.5, p.knot_height * 0.5
    base = len(verts)
    verts.extend([(-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
                  (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)])
    faces.extend([
        (base + 0, base + 3, base + 2, base + 1),
        (base + 4, base + 5, base + 6, base + 7),
        (base + 0, base + 1, base + 5, base + 4),
        (base + 1, base + 2, base + 6, base + 5),
        (base + 2, base + 3, base + 7, base + 6),
        (base + 3, base + 0, base + 4, base + 7),
    ])


def count_vertices(p):
    """build_bow 会生成的顶点数，用来在实时重建前拦住过高的细分。"""
    n_seg = max(6, int(p.segments))
    n_ring = max(1, int(p.rings))
    # 每个环：上下两层 × (n_ring+1) 圈 × n_seg 点
    loop_part = 2 * (n_ring + 1) * n_seg
    total = 2 * loop_part
    if p.tail_length > 1e-9:
        # 两条飘带：各上下两层 × (n_len+1) 行 × 2 点，n_len = max(3, n_ring*2)
        n_len = max(3, n_ring * 2)
        total += 2 * 4 * (n_len + 1)
    total += 8      # 中心结
    return total


def build_bow(p):
    """生成蝴蝶结，返回 (verts, faces)。

    原点在中心结中心，Z 向上。环朝 ±X 展开，飘带朝 -Z 下垂。
    """
    n_seg = max(6, int(p.segments))
    n_ring = max(1, int(p.rings))
    verts, faces = [], []

    for side in (1.0, -1.0):
        rows = _petal_outline(p, side, n_seg, n_ring)
        _ribbon_surface(p, verts, faces, rows, side, n_seg, n_ring)

    if p.tail_length > 1e-9:
        for side in (1.0, -1.0):
            _tail_mesh(p, verts, faces, side, n_ring)

    _knot_mesh(p, verts, faces)

    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in v) for v in verts]
    return verts, faces
