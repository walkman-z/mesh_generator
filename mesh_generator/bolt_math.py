"""螺栓的数学层：六角头 + 光杆 + 螺纹杆 + 末端倒角，不依赖 bpy。

坐标：轴向沿 Z，六角头在 −Z 一侧、螺纹杆伸向 +Z，原点在头与杆的交界处。

螺纹不是真的螺旋面（那需要扫掠），而是**沿轴向按 V 形牙起伏的外圆**：
在杆的每一圈上，半径随「高度 / 螺距」变化。这样看起来像螺纹、
side view 有锯齿，但拓扑仍是规则的环堆叠，顶点数与齿数无关。
"""

import math

from . import solid_math

TAU = 2.0 * math.pi


class BoltParams:
    """螺栓的参数（纯属性名与算子一一对应）。"""

    __slots__ = (
        'shaft_radius', 'shaft_length', 'thread_length',
        'thread_depth', 'pitch', 'segments', 'shaft_rows',
        'head_radius', 'head_height', 'head_chamfer',
        'tip_chamfer', 'scale',
    )

    def __init__(self):
        self.shaft_radius = 0.09      # 螺纹杆半径（牙顶处）
        self.shaft_length = 0.9       # 杆长（不含头）
        self.thread_length = 0.75     # 带螺纹的段长（从头开始算）
        self.thread_depth = 0.008     # 螺纹牙深（约半径的 9%）
        self.pitch = 0.09             # 螺距
        self.segments = 24            # 杆的一圈分几段
        self.shaft_rows = 32          # 杆沿轴向分几行（影响螺纹的平滑度）

        self.head_radius = 0.16       # 六角头的外接圆半径
        self.head_height = 0.10       # 头的高度
        self.head_chamfer = 0.18      # 头顶倒角占头高的比例

        self.tip_chamfer = 0.06       # 杆末端的倒角长度
        self.scale = 1.0


def count_vertices(p):
    """build_bolt 会生成的顶点数。"""
    seg = max(3, int(p.segments))
    rows = max(2, int(p.shaft_rows))
    # 杆：rows 圈，每圈 seg 点；末端收成一点（不占圈）
    total = rows * seg
    # 杆末端尖点
    total += 1
    # 头：三圈（底 / 柱身 / 倒角后的小六角）+ 头顶封口圆心
    total += 3 * seg + 1
    return total


def _shaft_point(p, j, z, seg):
    """杆在高度 z、角度索引 j 处的点。带螺纹时半径随高度起伏。"""
    th = TAU * j / seg
    r = p.shaft_radius
    if p.thread_length > 1e-6 and z >= -1e-6:
        t = min(z / p.thread_length, 1.0)
        if t < 0.999:
            # 螺纹：V 形牙，牙底 = 半径 − 牙深
            depth = max(0.0, p.thread_depth)
            fade = solid_math.smoothstep(min(t / 0.12, 1.0))   # 根部平滑起步
            r -= depth * (0.5 - 0.5 * math.cos(TAU * (z / max(p.pitch, 1e-6)))) * fade
            # 每圈按角度也错开一点，从某些角度看更像螺旋
            r -= depth * 0.12 * math.sin(TAU * (z / max(p.pitch, 1e-6)) - th)
    return (r * math.cos(th), r * math.sin(th), z)


def build_bolt(p):
    """生成螺栓，返回 (verts, faces)。头在 −Z，杆向 +Z。"""
    seg = max(3, int(p.segments))
    rows = max(2, int(p.shaft_rows))
    verts, faces = [], []
    L = max(1e-5, p.shaft_length)
    tip = max(0.0, p.tip_chamfer)

    # ---------- 杆 ----------
    row_base = []
    for k in range(rows):
        z = L * k / rows
        # 末端倒角：最后一段把半径收一点
        base = len(verts)
        for j in range(seg):
            th = TAU * j / seg
            r = p.shaft_radius
            if p.thread_length > 1e-6 and z >= -1e-6:
                t = min(z / p.thread_length, 1.0)
                if t < 0.999:
                    depth = max(0.0, p.thread_depth)
                    fade = solid_math.smoothstep(min(t / 0.12, 1.0))
                    r -= depth * (0.5 - 0.5 * math.cos(TAU * (z / max(p.pitch, 1e-6)))) * fade
                    r -= depth * 0.12 * math.sin(TAU * (z / max(p.pitch, 1e-6)) - th)
            if tip > 1e-9 and z > L - tip:
                f = (z - (L - tip)) / tip
                r *= max(0.02, 1.0 - solid_math.smoothstep(f) * 0.85)
            verts.append((r * math.cos(th), r * math.sin(th), z))
        row_base.append(base)

    for k in range(rows - 1):
        a, b = row_base[k], row_base[k + 1]
        for j in range(seg):
            j2 = (j + 1) % seg
            faces.append((a + j, a + j2, b + j2, b + j))

    # 杆末端收成一点：由**倒数第二圈**（k = rows-1）扇到轴心尖点。
    # 最后一圈（k = rows）在倒角后已经很小，直接不用它，
    # 免得「一小圈 + 一圈扇形」产生同向重复边。
    cap = len(verts)
    verts.append((0.0, 0.0, L))
    use = row_base[rows - 1]
    for j in range(seg):
        j2 = (j + 1) % seg
        faces.append((cap, use + j, use + j2))

    # ---------- 六角头 ----------
    hr = max(1e-5, p.head_radius)
    hh = max(1e-5, p.head_height)
    hc = min(max(p.head_chamfer, 0.0), 0.9)

    def head_ring(z, shrink):
        base = len(verts)
        for j in range(seg):
            th = TAU * j / seg
            r = solid_math.hex_radius(th, hr * shrink)
            verts.append((r * math.cos(th), r * math.sin(th), z))
        return base

    h0 = head_ring(0.0, 1.0)                       # 头底面（贴着杆）
    h1 = head_ring(-hh * (1.0 - hc), 1.0)          # 六角柱身顶
    h2 = head_ring(-hh, 1.0 - hc * 0.55)           # 倒角后的小六角

    for a, b in ((h0, h1), (h1, h2)):
        for j in range(seg):
            j2 = (j + 1) % seg
            faces.append((a + j, b + j, b + j2, a + j2))

    # 头顶封口
    ht = len(verts)
    verts.append((0.0, 0.0, -hh))
    for j in range(seg):
        j2 = (j + 1) % seg
        faces.append((ht, h2 + j2, h2 + j))

    # 头底面是**环形**：六角外沿 ↔ 杆的底圈（杆从这里长出去）。
    # 不能用整块圆盘封，否则杆底圈的那条边只被杆用到，成为非流形边。
    s0 = row_base[0]
    for j in range(seg):
        j2 = (j + 1) % seg
        faces.append((h0 + j, h0 + j2, s0 + j2, s0 + j))

    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in v) for v in verts]
    return verts, faces
