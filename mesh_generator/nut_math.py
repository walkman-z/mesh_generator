"""螺母的数学层：六角外轮廓 + 中心圆孔 + 上下倒角，不依赖 bpy。

坐标：轴向沿 Z，六角柱体高度对称地跨过原点。

俯视是正六边形，中间一个圆孔。孔的上下口和六角柱体的上下边都做了
倒角（chamfer），这是真实螺母的样子 —— 内孔边有一圈斜面，戴上去顺滑。
"""

import math

from . import solid_math

TAU = 2.0 * math.pi


class NutParams:
    """螺母的参数（纯数据，属性名与算子一一对应）。"""

    __slots__ = (
        'across_flats', 'thickness', 'bore_radius',
        'chamfer', 'bore_chamfer', 'segments', 'scale',
    )

    def __init__(self):
        self.across_flats = 0.28    # 对边距离（六角形两条平行边的距离）
        self.thickness = 0.12       # 厚度（沿 Z）
        self.bore_radius = 0.10     # 中心孔半径
        self.chamfer = 0.16         # 外六角的上下倒角占厚度的比例
        self.bore_chamfer = 0.22    # 孔的上下倒角占厚度的比例
        self.segments = 24          # 圆孔的分段数
        self.scale = 1.0


def count_vertices(p):
    """build_nut 会生成的顶点数。"""
    seg = max(3, int(p.segments))
    # 外六角：底、下倒角口、上倒角口、顶 —— 4 圈
    # 内孔：同样 4 圈
    return 4 * seg * 2


def build_nut(p):
    """生成螺母，返回 (verts, faces)。"""
    seg = max(3, int(p.segments))
    verts, faces = [], []
    h = max(1e-5, p.thickness) * 0.5
    af = max(1e-5, p.across_flats)
    circum = af / math.cos(math.pi / 6.0)      # 外接圆半径
    bore = max(1e-5, p.bore_radius)

    # 倒角过小时上下两圈几乎重合、面会退化成零面积。保底一个很小的值。
    ch = max(min(max(p.chamfer, 0.0), 0.45) * h * 2.0, h * 0.02)
    bch = max(min(max(p.bore_chamfer, 0.0), 0.45) * h * 2.0, h * 0.02)

    def outer_ring(z, shrink):
        base = len(verts)
        for j in range(seg):
            th = TAU * j / seg
            r = solid_math.hex_radius(th, circum * shrink)
            verts.append((r * math.cos(th), r * math.sin(th), z))
        return base

    def inner_ring(z, grow):
        base = len(verts)
        for j in range(seg):
            th = TAU * j / seg
            r = bore + grow
            verts.append((r * math.cos(th), r * math.sin(th), z))
        return base

    # 外轮廓：从底到顶 4 圈（底部倒角 → 直壁 → 顶部倒角）
    o0 = outer_ring(-h, 1.0 - ch * 0.55)       # 底面（倒角后的较小六角）
    o1 = outer_ring(-h + ch, 1.0)              # 直壁下沿
    o2 = outer_ring(h - ch, 1.0)               # 直壁上沿
    o3 = outer_ring(h, 1.0 - ch * 0.55)        # 顶面

    for a, b in ((o0, o1), (o1, o2), (o2, o3)):
        for j in range(seg):
            j2 = (j + 1) % seg
            faces.append((a + j, b + j, b + j2, a + j2))

    # 内孔：倒角让孔口变大（锥形），中间是直孔
    i0 = inner_ring(-h, bch)                    # 底面孔口
    i1 = inner_ring(-h + bch, 0.0)              # 直孔下沿
    i2 = inner_ring(h - bch, 0.0)               # 直孔上沿
    i3 = inner_ring(h, bch)                     # 顶面孔口

    for a, b in ((i0, i1), (i1, i2), (i2, i3)):
        for j in range(seg):
            j2 = (j + 1) % seg
            faces.append((a + j, a + j2, b + j2, b + j))

    # 顶面 / 底面的环形面：外圈 ↔ 内孔口
    # 外壁用 (o+j, o+j2, ...) 表示 o+j→o+j2；环形面必须反向使用这条边。
    for j in range(seg):
        j2 = (j + 1) % seg
        faces.append((o3 + j2, o3 + j, i3 + j, i3 + j2))      # 顶
        faces.append((o0 + j, o0 + j2, i0 + j2, i0 + j))      # 底

    # 全套面绕向一致但整体朝内 —— 统一反向一次，让法线朝外
    faces = [tuple(reversed(fc)) for fc in faces]

    if p.scale != 1.0:
        verts = [tuple(c * p.scale for c in v) for v in verts]
    return verts, faces
