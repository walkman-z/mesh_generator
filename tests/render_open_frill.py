"""开链褶边与高倍细分的预览渲染。

1) 开口带子上选中一段连续边界边，两端自由；
2) 同一段上 2 / 3 / 6 倍细分，看加密后的褶是否仍然均匀。

输出 renders/open_*.png、renders/ratio*_*.png。
"""

import math
import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
sys.path.insert(0, WS + r"\tests")

import bmesh  # noqa: E402
import bpy  # noqa: E402
import render_utils as u  # noqa: E402


def make_strip(n=20, width=0.25, height=1.2):
    """开口的带状布片：下缘是一条开链边界。"""
    me = bpy.data.meshes.new("strip")
    bm = bmesh.new()
    top, bot = [], []
    for i in range(n):
        x = (i - (n - 1) / 2) * width
        top.append(bm.verts.new((x, 0.0, height)))
        bot.append(bm.verts.new((x, 0.0, 0.0)))
    for i in range(n - 1):
        bm.faces.new((top[i], top[i + 1], bot[i + 1], bot[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()
    obj = bpy.data.objects.new("布片", me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def add_frill_open(obj, n, params, partial=None):
    """选中下缘的一段（partial=None 时选全段）边界边并生成。"""
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(obj.data)
    bm.edges.ensure_lookup_table()
    lower = [e for e in bm.edges if all(abs(v.co.z) < 1e-6 for v in e.verts)]
    lower.sort(key=lambda e: e.verts[0].co.x)
    sel = lower if partial is None else lower[partial[0]:partial[1]]
    for e in bm.edges:
        e.select = False
    for e in sel:
        e.select = True
    bmesh.update_edit_mesh(obj.data)
    assert bpy.ops.meshgen.add_frill(**params) == {'FINISHED'}, "生成失败"
    s = obj.meshgen_frill
    assert s.rebuild_error == "", s.rebuild_error
    bpy.ops.object.mode_set(mode='OBJECT')
    return s


def main():
    u.setup()
    base = dict(waves_big=5, amp_big=0.85, peak_width=0.65, crease_smooth=0.35,
                flare_edge=90.0, levels=2, rows_per_level=3, waves_small=0,
                ruffle_width=0.5)

    # 1) 整段开链
    for name, params in (("open_all", dict(base)),
                         ("open_partial", dict(base))):
        u.clear_scene()
        obj = make_strip()
        part = None if name == "open_all" else (4, 14)
        s = add_frill_open(obj, 20, params, partial=part)
        u.set_solid()
        u.point_camera(u.world_points([obj], lambda co: co.z < 0.45), 30, -28, margin=1.08, lens=50)
        u.render(f"{name}_iso.png")
        u.point_camera(u.world_points([obj], lambda co: co.z < 0.45), 78, 0, margin=1.06, lens=50)
        u.render(f"{name}_top.png")

    # 2) 细分倍数：2 / 3 / 6（三角 + 四边）
    for ratio in (2, 3, 6):
        u.clear_scene()
        obj = make_strip()
        s = add_frill_open(obj, 20, dict(base, subdiv=ratio, transition='TRI'),
                           partial=(2, 18))
        u.set_solid()
        u.point_camera(u.world_points([obj], lambda co: co.z < 0.45), 26, -25, margin=1.08, lens=50)
        u.render(f"ratio{ratio}_iso.png")
        u.point_camera(u.world_points([obj], lambda co: co.z < 0.45), 76, 0, margin=1.06, lens=50)
        u.render(f"ratio{ratio}_top.png")

    print("RENDER_DONE")


main()
