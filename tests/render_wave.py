"""波浪化预览：直线边 + 环形边，对称 / 单边两种模式。

对着 D:/tmp/curve.blend 的两个样例（对称褶、单边褶）的形态做对比。
输出 renders/wave_*.png。
"""

import math
import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
sys.path.insert(0, WS + r"\tests")

import bmesh  # noqa: E402
import bpy  # noqa: E402
import render_utils as u  # noqa: E402


def make_strip(n=36, width=2.0, height=2.0):
    """平直布带：上排是缝线（不动），下排要波浪化。"""
    me = bpy.data.meshes.new("strip")
    bm = bmesh.new()
    top, bot = [], []
    for i in range(n):
        x = -width / 2 + width * i / (n - 1)
        top.append(bm.verts.new((x, 0.0, height)))
        bot.append(bm.verts.new((x, 0.0, 0.0)))
    for i in range(n - 1):
        bm.faces.new((top[i], top[i + 1], bot[i + 1], bot[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()
    o = bpy.data.objects.new("布带", me)
    bpy.context.scene.collection.objects.link(o)
    return o


def make_skirt(n=48, height=1.2):
    """开口的圆柱裙：下缘一圈边界环要波浪化。"""
    me = bpy.data.meshes.new("skirt")
    bm = bmesh.new()
    bot, top = [], []
    for i in range(n):
        th = 2 * math.pi * i / n
        bot.append(bm.verts.new((math.cos(th), math.sin(th), 0.0)))
        top.append(bm.verts.new((math.cos(th) * 0.6, math.sin(th) * 0.6, height)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()
    o = bpy.data.objects.new("裙", me)
    bpy.context.scene.collection.objects.link(o)
    return o


def wave(obj, lower_only=True, **params):
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(obj.data)
    bm.edges.ensure_lookup_table()
    zmin = min(v.co.z for v in bm.verts)
    for e in bm.edges:
        e.select = all(abs(v.co.z - zmin) < 1e-6 for v in e.verts)
    bmesh.update_edit_mesh(obj.data)
    assert bpy.ops.meshgen.wave_edges(**params) == {'FINISHED'}
    s = obj.meshgen_wave
    assert s.rebuild_error == "", s.rebuild_error
    bpy.ops.object.mode_set(mode='OBJECT')
    return s


def main():
    u.setup()
    base = dict(amplitude=0.25, count=12, bulge=1.0, mid_width=0.6)

    # 1) 直边：对称 vs 单边
    for name, extra in (("sym", dict(one_side=False)),
                        ("one", dict(one_side=True)),
                        ("one_flip", dict(one_side=True, flip=True))):
        u.clear_scene()
        obj = make_strip()
        obj.color = u.SKIN
        wave(obj, **dict(base, **extra))
        u.set_solid()
        pts = u.world_points([obj])
        u.point_camera(pts, 3, 0, margin=1.10, lens=55)
        u.render(f"wave_strip_{name}_front.png")
        u.point_camera(pts, 55, -35, margin=1.06, lens=50)
        u.render(f"wave_strip_{name}_iso.png")

    # 2) 环形边（裙摆）：对称 / 单边
    for name, extra in (("sym", dict(one_side=False)),
                        ("one", dict(one_side=True))):
        u.clear_scene()
        obj = make_skirt()
        obj.color = u.SKIN
        wave(obj, **dict(base, count=14, **extra))
        u.set_solid()
        pts = u.world_points([obj])
        u.point_camera(pts, 22, -35, margin=1.08, lens=50)
        u.render(f"wave_skirt_{name}_iso.png")
        u.point_camera(pts, 78, 0, margin=1.06, lens=50)
        u.render(f"wave_skirt_{name}_top.png")

    # 3) 饱满度对比（中段越宽，峰越饱满、相邻峰互相探入）
    for name, bulge in (("bulge1", 1.0), ("bulge2", 2.2)):
        u.clear_scene()
        obj = make_skirt()
        obj.color = u.SKIN
        wave(obj, amplitude=0.3, count=14, mid_width=0.7, bulge=bulge)
        u.set_solid()
        pts = u.world_points([obj])
        u.point_camera(pts, 22, -35, margin=1.08, lens=50)
        u.render(f"wave_skirt_{name}_iso.png")

    # 4) 随机起伏：均匀 / ±30% / 换种子 / 叠加振幅渐变
    for name, extra in (
            ("uniform", dict(jitter=0.0)),
            ("jitter30", dict(jitter=0.3, seed=1)),
            ("jitter30_seed2", dict(jitter=0.3, seed=2)),
            ("jitter40_grad", dict(jitter=0.4, seed=3, amp_end=2.4))):
        u.clear_scene()
        obj = make_skirt()
        obj.color = u.SKIN
        wave(obj, amplitude=0.25, count=16, bulge=1.0, mid_width=0.6, **extra)
        u.set_solid()
        pts = u.world_points([obj])
        u.point_camera(pts, 22, -35, margin=1.08, lens=50)
        u.render(f"wave_jitter_{name}_iso.png")
        u.point_camera(pts, 3, 0, margin=1.08, lens=50)
        u.render(f"wave_jitter_{name}_front.png")

    # 5) 波形形状：正弦 vs 方形（平台 + 陡直折痕）
    for name, extra in (
            ("sine", dict(shape='SINE')),
            ("square", dict(shape='SQUARE')),
            ("square_jitter", dict(shape='SQUARE', jitter=0.3, seed=5))):
        u.clear_scene()
        obj = make_skirt()
        obj.color = u.SKIN
        wave(obj, amplitude=0.25, count=12, bulge=1.0, mid_width=0.6, **extra)
        u.set_solid()
        pts = u.world_points([obj])
        u.point_camera(pts, 22, -35, margin=1.08, lens=50)
        u.render(f"wave_shape_{name}_iso.png")
        u.point_camera(pts, 78, 0, margin=1.06, lens=50)
        u.render(f"wave_shape_{name}_top.png")

    # 6) 直边上的方形波（正对着看，跳变最清楚）
    u.clear_scene()
    obj = make_strip()
    obj.color = u.SKIN
    wave(obj, amplitude=0.3, count=8, bulge=1.0, mid_width=0.6, shape='SQUARE')
    u.set_solid()
    pts = u.world_points([obj])
    u.point_camera(pts, 3, 0, margin=1.10, lens=55)
    u.render("wave_shape_square_strip_front.png")
    u.point_camera(pts, 55, -28, margin=1.08, lens=50)
    u.render("wave_shape_square_strip_iso.png")

    # 7) 等弧长对比：大振幅下，参数等分 vs 等弧长（点数分布差异）
    for name, ea in (("param", False), ("arc", True)):
        u.clear_scene()
        obj = make_strip()
        obj.color = u.SKIN
        wave(obj, amplitude=0.45, count=6, bulge=1.0, mid_width=0.6,
             shape='SINE', even_arc=ea)
        u.set_solid()
        pts = u.world_points([obj])
        u.point_camera(pts, 3, 0, margin=1.10, lens=55)
        u.render(f"wave_evenarc_{name}_front.png")

    print("RENDER_DONE")


main()
