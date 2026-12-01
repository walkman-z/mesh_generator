"""折扇的数学层：折裥扇面 + 扇骨，不依赖 bpy，纯计算。

结构（轴心在原点，扇面朝 +Y 张开、厚度沿 +Z）：

        ╱│╲╱│╲╱│╲         ← 扇面外缘呈锯齿（折裥）
       ╱ │ ╱ │ ╱ │
      ●──┼──●──┼──●       ← 轴心（所有扇骨交汇处）
       ╲ │ ╲ │ ╲ │
        ╲│╱ ╲│╱ ╲│╱

- **扇面**是一圈折裥：沿角度方向前进时，半径按“折裥”方波起伏（外缘是锯齿轮廓），
  同时折片本身有厚度。
- **展开角度**：从 0° 到 angle，所有扇骨绕轴心均匀分布。
- **扇骨**：每个折痕处一根细长条，从轴心延伸到略超出外缘。

几何实现的取舍：
用**双层折片**——每一折有“外面”和“里面”两个面，在折痕处相接，
形成真正的锯齿截面（不是单面片）。这样从任何角度看都有实体感。

坐标：扇骨方向在 XY 平面内，厚度沿 Z。轴心在原点。
"""

import math
from math import sin, cos, pi, radians


class FanParams:
    """折扇的参数（纯数据，属性名与算子属性一一对应）。"""

    __slots__ = (
        'outer_radius', 'inner_radius', 'angle', 'start_angle',
        'ribs', 'pleat_depth', 'thickness',
        'edge_curve',
        'rib_width', 'rib_thickness', 'rib_extension',
        'scale',
    )

    def __init__(self):
        self.outer_radius = 1.0     # 扇面外缘半径
        self.inner_radius = 0.18    # 扇面内缘半径（轴心到扇面起点的距离）
        self.angle = 150.0          # 展开角度（度）
        self.start_angle = -75.0    # 起始方向（度），默认让扇面朝 +Y 居中张开

        self.ribs = 16              # 扇骨数（= 折裥数），偶数
        self.pleat_depth = 0.03     # 折裥起伏深度：外缘在半径上的一进一出
        self.thickness = 0.012      # 扇面厚度
        self.edge_curve = 0.10      # 外缘的圆弧度：0 = 直边（弦），1 = 完整圆弧

        self.rib_width = 0.022      # 扇骨宽度
        self.rib_thickness = 0.014  # 扇骨厚度
        self.rib_extension = 0.04   # 扇骨超出扇面外缘的长度

        self.scale = 1.0


def _polarize(r, theta):
    """极坐标 → 直角坐标（扇面在 XY 平面）。"""
    return (r * cos(theta), r * sin(theta), 0.0)


def _rib_angles(p):
    """每根扇骨的方向（弧度）。"""
    n = max(2, int(p.ribs))
    a0 = radians(p.start_angle)
    a1 = a0 + radians(p.angle)
    return [a0 + (a1 - a0) * k / (n - 1) for k in range(n)]


def _outer_radius_at(t, p):
    """外缘在参数 t（0..1，沿扇面环向）处的半径。

    edge_curve 控制外缘的形状：
    - 0 时外缘是一条直线弦（圆心到外缘的中点更近）
    - 1 时外缘是一条完整圆弧（半径恒定）
    用 r = R · (1 - (1-c)·(1 - cos(Δθ/2) 归一)) 的近似，这里直接用余弦插值。
    """
    a = radians(p.angle)
    if a < 1e-6:
        return p.outer_radius
    # t 处距离扇面中心的角度偏差（0..1）
    dev = abs(t - 0.5) * 2.0
    # 弦：半径按 1/cos 缩短；圆弧：恒定
    chord_r = p.outer_radius * cos(dev * a * 0.5)
    return chord_r + (p.outer_radius - chord_r) * min(max(p.edge_curve, 0.0), 1.0)


def build_fan(p):
    """生成折扇，返回 (verts, faces)。

    分区：
    1. 扇面：ribs 个折片，每个折片是一段“扇形带”，相邻折片在外缘处
       半径错开 pleat_depth（形成锯齿）。每个折片有上下两层 + 侧边。
    2. 扇骨：每根扇骨是一条细长条（有厚度），从轴心到外缘之外。
    """
    n = max(2, int(p.ribs))
    if n % 2:
        n += 1
    angles = _rib_angles(p)
    r_in = max(0.0, p.inner_radius)
    thick = max(1e-5, p.thickness)
    pdepth = p.pleat_depth

    verts, faces = [], []

    def add_quad(a, b, c, d):
        faces.append((a, b, c, d))

    # ---------- 扇面：每个折片是一块带厚度的带子 ----------
    # 每个折片单独生成（不共享顶点），但**顶面与底面各自闭环**，
    # 侧边按顶面边的反向走 —— 这样不会出现同向重复边。
    SEG = 3                      # 每个折片沿环向的细分
    RO = 3                       # 沿径向的细分行数
    m = SEG + 1

    for i in range(n - 1):
        ta = i / (n - 1)
        tb = (i + 1) / (n - 1)
        # 该折片的外缘半径：偶数片在外（+d），奇数片在内（-d），形成锯齿
        out_r = _outer_radius_at((ta + tb) * 0.5, p) + (
            pdepth if i % 2 == 0 else -pdepth)
        in_r = r_in

        # 上下两层：层 0 = +z，层 1 = -z。每层是一个 (RO+1)×m 的网格。
        layers = []
        for zoff in (thick * 0.5, -thick * 0.5):
            base = len(verts)
            for ri in range(RO + 1):
                t_r = ri / RO
                for si in range(m):
                    t_s = si / SEG
                    ang = angles[i] + (angles[i + 1] - angles[i]) * t_s
                    r = in_r + (out_r - in_r) * t_r
                    verts.append((r * cos(ang), r * sin(ang), zoff))
            layers.append(base)
        top, bot = layers

        # 顶面：正常绕向（外法线朝 +Z）
        for ri in range(RO):
            for si in range(SEG):
                a = top + ri * m + si
                faces.append((a, a + 1, a + m + 1, a + m))
        # 底面：绕向反过来（外法线朝 -Z）
        for ri in range(RO):
            for si in range(SEG):
                a = bot + ri * m + si
                faces.append((a + m, a + m + 1, a + 1, a))

        # 侧壁：沿折片边界一圈，绕向与相邻面相反。
        def wall(t0, t1, b0, b1):
            """顶面边 t0→t1 的侧壁：反向走 t1→t0，再落到底层。"""
            faces.append((t1, t0, b0, b1))

        # 左边界（si=0）与右边界（si=SEG）：径向边，从内到外
        for si in (0, SEG):
            for ri in range(RO):
                t0 = top + ri * m + si
                t1 = top + (ri + 1) * m + si
                b0 = bot + ri * m + si
                b1 = bot + (ri + 1) * m + si
                # 左边界顶面边是 (ri+1)→ri，右边界是 ri→(ri+1)
                if si == 0:
                    wall(t1, t0, b1, b0)
                else:
                    wall(t0, t1, b0, b1)
        # 内缘（ri=0）与外缘（ri=RO）
        for si in range(SEG):
            # 内缘顶面边 si→si+1
            wall(top + si, top + si + 1, bot + si, bot + si + 1)
            # 外缘顶面边 (si+1)→si
            lo = top + RO * m + si
            wall(lo + 1, lo, bot + RO * m + si + 1, bot + RO * m + si)

    # ---------- 扇骨：每条一根细长条 ----------
    rw = p.rib_width * 0.5
    rt = p.rib_thickness * 0.5
    for ang in angles:
        r_out = _outer_radius_at(
            (ang - radians(p.start_angle)) / max(1e-9, radians(p.angle)), p) \
            + p.rib_extension
        # 沿扇骨方向的单位向量与横向
        dx, dy = cos(ang), sin(ang)
        px, py = -dy, dx
        base = len(verts)
        # 8 个角点：从 r_in 到 r_out、横向 ±rw、竖向 ±rt
        for r, z in ((r_in, rt), (r_out, rt), (r_out, -rt), (r_in, -rt)):
            verts.append((r * dx + rw * px, r * dy + rw * py, z))
            verts.append((r * dx - rw * px, r * dy - rw * py, z))
        # 顶点顺序：0:(in,+s,+z) 1:(in,-s,+z) 2:(out,+s,+z) 3:(out,-s,+z)
        #           4:(in,+s,-z) 5:(in,-s,-z) 6:(out,+s,-z) 7:(out,-s,-z)
        b = base
        faces.extend([
            (b + 0, b + 2, b + 3, b + 1),   # 上
            (b + 4, b + 5, b + 7, b + 6),   # 下
            (b + 0, b + 1, b + 5, b + 4),   # 内端
            (b + 2, b + 6, b + 7, b + 3),   # 外端
            (b + 0, b + 4, b + 6, b + 2),   # +侧
            (b + 1, b + 3, b + 7, b + 5),   # -侧
        ])

    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in v) for v in verts]
    return verts, faces


def count_vertices(p):
    """build_fan 会生成的顶点数，用来在实时重建前拦住过高的细分。"""
    n = max(2, int(p.ribs))
    if n % 2:
        n += 1
    SEG, RO = 3, 3
    # 每个折片：上下两层 × (RO+1) × (SEG+1)
    web = (n - 1) * 2 * (RO + 1) * (SEG + 1)
    # 每根扇骨 8 个点
    ribs = n * 8
    return web + ribs


def build_fan_faces_ok(p):
    """拓扑自检用：返回 (verts, faces) 并做一次基本检查。"""
    v, f = build_fan(p)
    assert len(v) == count_vertices(p), \
        f"顶点估算不符：{len(v)} != {count_vertices(p)}"
    return v, f
