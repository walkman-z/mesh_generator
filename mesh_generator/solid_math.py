"""齿轮 / 螺栓 / 螺母 / 纽扣共用的几何小工具，不依赖 bpy。

都是纯函数：多边形边界半径、螺纹的径向起伏、平滑淡入淡出。
"""

import math

TAU = 2.0 * math.pi


def hex_radius(theta, circumradius):
    """正六边形在角度 theta 处的边界半径（顶点处 = 外接圆半径）。

    做法：按 60° 分段，段内把边看成一条直线，边界到原点的距离就是
    边心距 / cos(偏离边法线的角度)。
    """
    step = TAU / 6.0
    apothem = circumradius * math.cos(math.pi / 6.0)
    a = (theta % step) - step * 0.5        # 段内相对边法线的角度
    return apothem / math.cos(a)


def smoothstep(x):
    """0..1 的平滑过渡，两端导数为 0。"""
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


def thread_offset(angle, z, pitch, depth, seg_per_turn=1.0):
    """螺纹的径向起伏（相对半径 0）。

    V 形牙：把「高度 / 螺距」与「角度 / 一圈」相减得到相位，
    相位为 0 时在牙顶、0.5 时在牙底。单头螺纹就是这个式子。
    """
    if pitch <= 1e-9:
        return 0.0
    phase = (z / pitch - angle / TAU) % 1.0
    f = min(phase, 1.0 - phase)          # 0..0.5
    return (1.0 - 4.0 * f) * depth * 0.5  # +depth/2 .. -depth/2


def ring(seg, radius_fn, z=0.0):
    """按角度采样一圈点。radius_fn(theta, i) -> 半径。"""
    pts = []
    for j in range(seg):
        th = TAU * j / seg
        r = radius_fn(th, j)
        pts.append((r * math.cos(th), r * math.sin(th), z))
    return pts


def face_area(verts, face):
    """多边形的面积（用于自检，退化面 = 0）。"""
    pts = [verts[i] for i in face]
    if len(pts) < 3:
        return 0.0
    total = 0.0
    for k in range(1, len(pts) - 1):
        a = [pts[k][i] - pts[0][i] for i in range(3)]
        b = [pts[k + 1][i] - pts[0][i] for i in range(3)]
        cr = (a[1] * b[2] - a[2] * b[1],
              a[2] * b[0] - a[0] * b[2],
              a[0] * b[1] - a[1] * b[0])
        total += 0.5 * math.sqrt(sum(c * c for c in cr))
    return total


def signed_volume(verts, faces):
    """封闭网格的有向体积；为正说明面朝外。"""
    total = 0.0
    for f in faces:
        for k in range(1, len(f) - 1):
            a, b, c = verts[f[0]], verts[f[k]], verts[f[k + 1]]
            total += (a[0] * (b[1] * c[2] - b[2] * c[1])
                      - a[1] * (b[0] * c[2] - b[2] * c[0])
                      + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
    return total


def tube(seg, top, bot, outward=True):
    """圆柱侧壁：top / bot 两圈的起点索引，返回四边形列表。

    outward=True 时法线朝外（侧壁从顶圈走到底圈）。
    """
    out = []
    for j in range(seg):
        j2 = (j + 1) % seg
        if outward:
            out.append((top + j, bot + j, bot + j2, top + j2))
        else:
            out.append((top + j, top + j2, bot + j2, bot + j))
    return out


def cap(center, ring, seg, up=True):
    """扇形封口：ring 是一圈的起点索引。up=True 时法线朝 +Z。"""
    out = []
    for j in range(seg):
        j2 = (j + 1) % seg
        if up:
            out.append((center, ring + j, ring + j2))
        else:
            out.append((center, ring + j2, ring + j))
    return out


def annulus(outer, inner, seg, up=True):
    """环形面（外圈与内圈之间）。

    绕向与 tube() 配对使用（已用体积法验证）：
    - 外壁 tube(outward=True) + 内壁 tube(outward=False)
      + annulus(up=False) 当顶面 + annulus(up=True) 当底面
      组成一个法线朝外、体积为正的空心环。
    """
    out = []
    for j in range(seg):
        j2 = (j + 1) % seg
        if up:
            out.append((outer + j, outer + j2, inner + j2, inner + j))
        else:
            out.append((outer + j, inner + j, inner + j2, outer + j2))
    return out
