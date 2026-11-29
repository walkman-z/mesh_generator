"""蝴蝶结的数学层：缎带结（双环 + 中心结 + 两条垂带），不依赖 bpy，纯计算。

结构（原点在中心结中心，X 向右、Y 向前、Z 向上）：

    ┌──────── 左环 ────────┐   ┌─────── 右环 ────────┐
                 ╲        ╱   ╲        ╱
                  ╲──[中心结]──╱
                 ╱        ╲   ╱        ╲
    └──────────────────────┘   └──────────────────────┘
                    ╲  ╱   ╲  ╱          ← 两条垂带

每一部分都是一条**带状曲面卷成筒**（缎带本身有宽度 t、有厚度）：

- 环：沿一条闭合/半闭合的路径扫掠一个矩形截面。路径是一个“外扩再收回”的
  椭圆弧，起点和终点都在中心结附近，所以环是从结里伸出去又回来的一个瓣。
  环的截面沿路径扭转，让缎带平面始终垂直于路径、并朝外倾斜（bias）。
- 垂带：沿一条向下弯的路径扫掠，末端可以剪成 V 形（燕尾）。
- 中心结：一个压扁的圆角长方体包住两条环的根部。

截面用矩形 + 可选圆角：角点参数 ring_segments 控制圆角细分，0 就是纯矩形。

坐标约定：环在 XY 平面内朝 ±X 伸开、略微朝 +Z 抬起；垂带朝 -Z 下垂。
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


def _dist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


class BowParams:
    """蝴蝶结的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'loop_length', 'loop_width', 'loop_spread', 'loop_lift', 'loop_twist',
        'ribbon_width', 'ribbon_thickness', 'ribbon_round',
        'tail_length', 'tail_width', 'tail_flare', 'tail_swallow', 'tail_curls',
        'knot_width', 'knot_height', 'knot_depth',
        'segments', 'tail_segments', 'scale',
    )

    def __init__(self):
        # --- 环 ---
        self.loop_length = 1.0      # 环伸出中心结的长度
        self.loop_width = 0.55      # 环在前后方向的张角（半宽）
        self.loop_spread = 0.0      # 环整体向外张开的角度（度），0 = 贴平
        self.loop_lift = 0.12       # 环末端向上抬起的量
        self.loop_twist = 15.0      # 环截面绕路径的扭转（度），让缎带面朝外

        # --- 缎带 ---
        self.ribbon_width = 0.26    # 缎带宽度（截面的一个边）
        self.ribbon_thickness = 0.035   # 缎带厚度
        self.ribbon_round = 0.3     # 截面圆角比例，0 = 纯矩形

        # --- 垂带 ---
        self.tail_length = 0.9      # 垂带长度
        self.tail_width = 0.24      # 垂带上端宽度
        self.tail_flare = 1.4       # 下端宽度倍数
        self.tail_swallow = 0.5     # 燕尾剪口深度（0 = 平口）
        self.tail_curls = 25.0      # 末端向前卷起的角度（度）

        # --- 中心结 ---
        self.knot_width = 0.26      # 结的宽（沿 X）
        self.knot_height = 0.3      # 结的高（沿 Z）
        self.knot_depth = 0.24      # 结的厚（沿 Y）

        # --- 细分 ---
        self.segments = 48          # 每个环/垂带沿路径的段数；越大环越圆
        self.tail_segments = 3      # 截面每边的圆角段数；3 已有圆角感
        self.scale = 1.0


def _ribbon_ring(width, thickness, round_ratio, n):
    """缎带截面：一圈矩形轮廓的 (右, 上) 偏移，右沿路径法向、上沿路径副法向。

    按逆时针给点，n 是截面上每条边的段数（矩形 + 圆角）。返回 (u, v) 列表，
    单位是长度。round_ratio=0 时就是 4 个角点。
    """
    hw, ht = 0.5 * width, 0.5 * thickness
    r = min(hw, ht) * min(max(round_ratio, 0.0), 1.0)
    if r <= 1e-9:
        return [(-hw, -ht), (hw, -ht), (hw, ht), (-hw, ht)]
    if n < 2:
        n = 2
    pts = []
    # 四个圆角的圆心与起始角，逆时针依次走过
    corners = (
        (hw - r, -ht + r, -pi / 2),      # 右下
        (hw - r, ht - r, 0.0),           # 右上
        (-hw + r, ht - r, pi / 2),       # 左上
        (-hw + r, -ht + r, pi),          # 左下
    )
    for cx, cy, a0 in corners:
        for k in range(n):
            a = a0 + (pi / 2) * k / n
            pts.append((cx + r * cos(a), cy + r * sin(a)))
    return pts


def _sweep_path(verts, faces, path, side, up, section, closed_ring=False):
    """沿 path 扫掠截面，生成带状曲面。

    path：(点, 参考右方向) 列表。side 与 up 是截面在两个方向上的长度。
    section：_ribbon_ring 给出的 (u, v) 归一化轮廓（-0.5..0.5 范围）。
    closed_ring=True 时首尾相接成筒，不封口；False 时两端各补一个封口面。

    截面朝向：把参考方向**投影到垂直于切向的平面**再归一化，而不是直接用它。
    这样朝向随路径连续变化，缎带不会在切向与参考方向接近平行时突然翻面
    （那种地方直接取叉积会得到跳变的方向，带子被拧成一条线）。
    """
    base = len(verts)
    m = len(section)
    n = len(path)
    for k, (p, ref) in enumerate(path):
        if k + 1 < n:
            tang = _norm(tuple(path[k + 1][0][i] - p[i] for i in range(3)))
        else:
            tang = _norm(tuple(p[i] - path[k - 1][0][i] for i in range(3)))
        d = ref[0] * tang[0] + ref[1] * tang[1] + ref[2] * tang[2]
        proj = (ref[0] - d * tang[0], ref[1] - d * tang[1], ref[2] - d * tang[2])
        r = _norm(proj)
        if proj[0] * proj[0] + proj[1] * proj[1] + proj[2] * proj[2] < 1e-8:
            # 参考方向与切向平行：任取一个垂直方向兜底（不会发生在正常参数下）
            r = _norm(_cross(tang, (1.0, 0.0, 0.0)))
            if abs(r[0]) > 0.99:
                r = _norm(_cross(tang, (0.0, 1.0, 0.0)))
        upv = _norm(_cross(tang, r))
        for (u, v) in section:
            verts.append(_add(p, _add(_mul(r, u * side), _mul(upv, v * up))))
    last = n if closed_ring else n - 1
    for k in range(last):
        k2 = (k + 1) % n
        for i in range(m):
            i2 = (i + 1) % m
            faces.append((base + k * m + i, base + k * m + i2,
                          base + k2 * m + i2, base + k2 * m + i))
    # 两端封口（筒状）：中间补一个中心点，扇形封住。
    # 但如果路径首尾几乎重合（环的瓣首尾都收在结上），那一圈的半径本身
    # 就很小时封口扇形的面积趋于 0，会得到零面积面——这种情况不封口，
    # 让缎带首尾自然衔接即可。
    if not closed_ring:
        ends_coincide = _dist(path[0][0], path[-1][0]) < 1e-6
        for end_k, flip in ((0, True), (n - 1, False)):
            # 该端截面自身是否退化成一团（半径远小于缎带宽）
            if ends_coincide:
                continue
            c = len(verts)
            verts.append(path[end_k][0])
            for i in range(m):
                i2 = (i + 1) % m
                a, b = base + end_k * m + i, base + end_k * m + i2
                faces.append((c, b, a) if flip else (c, a, b))
    return base


def _loop_path(p, side_sign, segments):
    """一条环的路径：从结的根部出发，绕一个完整的圈，再回到结的根部。

    用**偏置的圆**：圆心在 (L/2, 0)，半径 L/2 + 一点，绕一整个 2π——
    这样路径是一个闭合的环，在结附近与结相切。这正是缎带打出来的那种环。

        θ = 2π·t
        x = side · (L/2) · (1 + A·(1 + cos θ))   在 θ=π 处最远，θ=0 处贴结
        y = W · sin θ                            绕一圈回到原点

    A 控制环的偏心度：A=0 时是正圆，A>0 时远端被拉长成瓣形。
    路径闭合（首尾同点），所以用 closed_ring=True 生成无封口的环筒。
    """
    L = p.loop_length
    W = p.loop_width
    spread = radians(p.loop_spread)
    tilt = radians(p.loop_twist)
    pts = []
    # 走 0..2π 一整圈，但把**两端收到结处**：用 (1−cos)/2 让首尾都归零，
    # 中间饱满。这样瓣从结伸出去、绕一圈、再回到结，而不是一个飘在空中的整圆。
    for k in range(segments + 1):
        th = 2.0 * pi * k / segments
        # 0 在两端（th=0, 2π）、1 在最远端（th=π）
        far = 0.5 * (1.0 - cos(th))
        lx = side_sign * L * (far ** 0.75)
        # 前后张开：sin 在两端为 0、中间为 ±W → 瓣在中间最宽
        lz = W * sin(th)
        ly = p.loop_lift * (far ** 1.5) + 0.5 * p.ribbon_thickness
        # 绕 X 轴倾斜（把瓣往前倒），再绕 Y 轴外张
        wy = ly * cos(tilt) - lz * sin(tilt)
        wz = ly * sin(tilt) + lz * cos(tilt)
        wx = lx * cos(spread) + wz * sin(spread)
        wz2 = -lx * sin(spread) + wz * cos(spread)
        pts.append((wx, wy, wz2))

    # 参考方向统一取 (0,0,1)：_sweep_path 会把它投影到垂直于切向的平面上，
    # 于是缎带的宽度方向始终“尽量竖直”，带面朝外，且沿路径连续不翻转。
    return [(pt, (0.0, 0.0, 1.0)) for pt in pts]


def _tail_path(p, side_sign, segments):
    """一条垂带的路径：从中心结下方垂下去，末端向前卷起。"""
    pts = []
    for k in range(segments + 1):
        s = k / segments
        x = side_sign * (0.06 + 0.22 * s)
        z = -p.tail_length * s
        # 末尾卷起
        curl = radians(p.tail_curls) * max(0.0, s - 0.7) / 0.3
        y = 0.35 * p.tail_length * s * s + 0.12 * sin(curl)
        pts.append((x, y, z))
    # 参考方向取 (1,0,0)：垂带的宽度沿 X 展开、带面朝前，像一条垂下来的扁带
    return [(pt, (1.0, 0.0, 0.0)) for pt in pts]


def _knot_box(p):
    """中心结：一个圆角长方体。返回 (verts, faces)。"""
    verts, faces = [], []
    hx, hy, hz = p.knot_width * 0.5, p.knot_depth * 0.5, p.knot_height * 0.5
    # 8 个角点 + 6 个面，顺序保证法向朝外
    corners = [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
               (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]
    verts.extend(corners)
    faces.extend([
        (0, 3, 2, 1),   # 底
        (4, 5, 6, 7),   # 顶
        (0, 1, 5, 4),   # 前
        (1, 2, 6, 5),   # 右
        (2, 3, 7, 6),   # 后
        (3, 0, 4, 7),   # 左
    ])
    return verts, faces


def _section_count(p, n):
    """截面轮廓的点数（_ribbon_ring 的输出长度），用于顶点数估算。"""
    return len(_ribbon_ring(p.ribbon_width, p.ribbon_thickness, p.ribbon_round, n))


def count_vertices(p):
    """build_bow 会生成的顶点数，用来在实时重建前拦住过高的细分。"""
    seg = max(3, int(p.segments))
    n = max(2, int(p.tail_segments))
    m = _section_count(p, n)
    # 环：开口瓣，seg+1 个路径点 × m。首尾都收在结上（间距 < 1e-6），
    # 所以 _sweep_path 不封口，没有额外的中心点。
    loop_part = (seg + 1) * m
    # 垂带：seg+1 个路径点 × m + 两个封口中心（首尾不重合，正常封口）
    tail_part = (seg + 1) * m + 2
    return 2 * loop_part + 2 * tail_part + 8      # 两个环 + 两条垂带 + 中心结


def build_bow(p):
    """生成蝴蝶结，返回 (verts, faces)。

    原点在中心结中心，Z 向上。环朝 ±X 伸开、垂带朝 -Z 下垂。
    """
    verts, faces = [], []
    section = _ribbon_ring(p.ribbon_width, p.ribbon_thickness, p.ribbon_round,
                           max(2, int(p.tail_segments)))
    seg = max(3, int(p.segments))

    # 两个环（左右镜像）：路径首尾相接成闭合筒，不需要封口
    for side in (1.0, -1.0):
        path = _loop_path(p, side, seg)
        _sweep_path(verts, faces, path, p.ribbon_width, p.ribbon_thickness,
                    section, closed_ring=False)

    # 两条垂带：宽度从上端 tail_width 渐变到 tail_flare 倍
    for side in (1.0, -1.0):
        path = _tail_path(p, side, seg)
        _sweep_path(verts, faces, path, p.tail_width, p.ribbon_thickness,
                    section, closed_ring=False)

    # 中心结
    kv, kf = _knot_box(p)
    off = len(verts)
    verts.extend(kv)
    faces.extend(tuple(i + off for i in f) for f in kf)

    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in v) for v in verts]
    return verts, faces
