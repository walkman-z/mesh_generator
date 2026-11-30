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
    base = dict(amplitude=0.25, count=12, peak_width=0.5, smooth=0.0)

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
        u.point_camera(pts, 12, -90, margin=1.06, lens=55)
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

    # 3) 峰宽对比（宽峰窄谷）
    u.clear_scene()
    obj = make_skirt()
    obj.color = u.SKIN
    wave(obj, amplitude=0.3, count=14, peak_width=0.75, smooth=0.5)
    u.set_solid()
    pts = u.world_points([obj])
    u.point_camera(pts, 22, -35, margin=1.08, lens=50)
    u.render("wave_skirt_peakwide_iso.png")

    print("RENDER_DONE")


main()
