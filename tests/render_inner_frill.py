"""内部边褶边预览：验证褶边从布面立起来、不穿进布里。

输出 renders/inner_*.png。
"""

import math
import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
sys.path.insert(0, WS + r"\tests")

import bmesh  # noqa: E402
import bpy  # noqa: E402
import render_utils as u  # noqa: E402


def make_cloth(nx=16, ny=8, radius=2.0, step=0.2, dth=0.2):
    """圆柱面片段：中间有横竖内部边，四周是边界。"""
    me = bpy.data.meshes.new("cloth")
    bm = bmesh.new()
    vs = {}
    for j in range(ny):
        for i in range(nx):
            th = (i - (nx - 1) / 2) * dth
            vs[(i, j)] = bm.verts.new((math.sin(th) * radius, j * step,
                                       math.cos(th) * radius - radius))
    for j in range(ny - 1):
        for i in range(nx - 1):
            bm.faces.new((vs[(i, j)], vs[(i + 1, j)], vs[(i + 1, j + 1)], vs[(i, j + 1)]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()
    obj = bpy.data.objects.new("布料", me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def add_inner(obj, row, params):
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(obj.data)
    bm.edges.ensure_lookup_table()
    for e in bm.edges:
        e.select = False
    y = row * 0.2
    sel = [e for e in bm.edges
           if abs(e.verts[0].co.y - y) < 1e-6 and abs(e.verts[1].co.y - y) < 1e-6]
    for e in sel:
        e.select = True
    bmesh.update_edit_mesh(obj.data)
    assert bpy.ops.meshgen.add_frill(**params) == {'FINISHED'}
    s = obj.meshgen_frill
    assert s.rebuild_error == "", s.rebuild_error
    bpy.ops.object.mode_set(mode='OBJECT')
    return s


def main():
    u.setup()
    base = dict(waves_big=4, amp_big=0.85, peak_width=0.65, crease_smooth=0.35,
                levels=2, rows_per_level=3, waves_small=0, transition='TRI', subdiv=2)

    # 1) 默认外张角 90：褶边应从布面立起来、向外翻
    for flare in (90.0, 60.0, 120.0):
        u.clear_scene()
        obj = make_cloth()
        add_inner(obj, 4, dict(base, ruffle_width=0.6, flare_edge=flare))
        u.set_solid()
        pts = u.world_points([obj])
        u.point_camera(pts, 18, -30, margin=1.10, lens=50)
        u.render(f"inner_f{int(flare)}_iso.png")
        u.point_camera(pts, 4, -90, margin=1.08, lens=55)
        u.render(f"inner_f{int(flare)}_side.png")

    # 2) 与边界开链对比（同一个物体上两条）
    u.clear_scene()
    obj = make_cloth()
    add_inner(obj, 4, dict(base, ruffle_width=0.6, flare_edge=90.0))
    u.set_solid()
    pts = u.world_points([obj])
    u.point_camera(pts, 70, 0, margin=1.08, lens=50)
    u.render("inner_top.png")

    print("RENDER_DONE")


main()
