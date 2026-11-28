"""渲染边界褶边预览：不同褶深 / 饱满度 / 外张角，俯视与侧视各一张。

用途：确认褶片形状与挑默认值。输出 renders/frill_*.png，
并打印自由边一圈的实测峰数、半径与 z 起伏。

用法（Git Bash，仓库根目录，先按 AGENTS.md 设置 BLENDER_USER_* 隔离变量）：
  blender --background --factory-startup --python tests/render_frill.py
"""

import math
import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
sys.path.insert(0, WS + r"\tests")

import bmesh  # noqa: E402
import bpy  # noqa: E402
import render_utils as u  # noqa: E402


def make_flared_skirt(n=64, r_top=0.55, r_bot=1.10, height=1.30):
    """一段开口的锥形裙壁：下缘就是可以挂褶边的边界循环边。"""
    me = bpy.data.meshes.new("skirt")
    bm = bmesh.new()
    top, bot = [], []
    for i in range(n):
        th = 2.0 * math.pi * i / n
        top.append(bm.verts.new((r_top * math.cos(th), r_top * math.sin(th), 0.0)))
        bot.append(bm.verts.new((r_bot * math.cos(th), r_bot * math.sin(th), -height)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((top[i], top[j], bot[j], bot[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()
    obj = bpy.data.objects.new("裙壁", me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def add_frill(obj, params):
    """选中下缘一圈边界边，用算子属性一次性生成褶边。

    参数必须在**生成时**就传进去：逐项 post-hoc 改会反复重建，bmesh 会复用
    被删顶点的索引，顶点表的顺序就不再是“每行依次追加”。
    """
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(obj.data)
    bm.edges.ensure_lookup_table()
    zmin = min(v.co.z for v in bm.verts)
    for e in bm.edges:
        e.select = all(abs(v.co.z - zmin) < 1e-6 for v in e.verts)
    bmesh.update_edit_mesh(obj.data)
    assert bpy.ops.meshgen.add_frill(**params) == {'FINISHED'}, "褶边生成失败"
    s = obj.meshgen_frill
    for k, v in params.items():          # 生效的参数必须与请求一致（无 clamp / 无失效）
        got = getattr(s, k)
        assert (isinstance(v, float) and abs(got - v) < 1e-6) or got == v, \
            f"参数 {k} 没生效: {got} != {v}"
    assert s.rebuild_error == "", s.rebuild_error
    bpy.ops.object.mode_set(mode='OBJECT')
    return s


def measure(obj, s):
    """自由边一圈的实测峰数、半径与 z 起伏，直接数几何，不信参数。

    不能按顶点索引切片：编辑模式提交后顶点表的顺序不保证是创建顺序。
    按拓扑找环：从缝线出发 BFS，最外层就是自由边那一圈。
    """
    import json
    seam = json.loads(s.loop_data)["indices"]
    me = obj.data
    nb = {}
    for e in me.edges:
        a, b = e.vertices
        nb.setdefault(a, []).append(b)
        nb.setdefault(b, []).append(a)
    ring = {i: 0 for i in seam}
    frontier, depth = list(seam), 0
    while frontier:
        nxt = []
        for v in frontier:
            for w in nb.get(v, ()):
                if w not in ring:
                    ring[w] = depth + 1
                    nxt.append(w)
        frontier, depth = nxt, depth + 1
    last = [i for i, d in ring.items() if d == depth - 1]
    co = [me.vertices[i].co for i in last]
    co.sort(key=lambda c: math.atan2(c.y, c.x))
    rs = [math.hypot(c.x, c.y) for c in co]
    zs = [c.z for c in co]
    mid = sorted(rs)[len(rs) // 2]
    # 数“上穿中位线”的次数：一个宽平台只算一个峰
    peaks = sum(1 for i in range(len(rs)) if rs[i - 1] <= mid < rs[i])
    print(f"  自由边 {len(rs)} 点：r {min(rs):.3f}..{max(rs):.3f}（起伏 {max(rs)-min(rs):.3f}）"
          f"，z 起伏 {max(zs)-min(zs):.3f}，峰数 {peaks}")
    return peaks, min(rs), max(rs), max(zs) - min(zs)


def shot(name, params, elev=22, azim=-35, lens=50):
    u.clear_scene()
    obj = make_flared_skirt()
    s = add_frill(obj, params)
    stats = measure(obj, s)
    u.set_solid()
    u.point_camera(u.world_points([obj], lambda co: co.z < -1.15), 74, 0, margin=1.06, lens=lens)
    u.render(f"{name}_top.png")
    u.point_camera(u.world_points([obj], lambda co: co.z < -1.15), 10, -22, margin=1.06, lens=55)
    u.render(f"{name}_edge.png")
    u.point_camera(u.world_points([obj]), elev, azim, margin=1.08, lens=lens)
    u.render(f"{name}_iso.png")
    return stats


def main():
    u.setup()
    # 默认参数（FrillParams 的默认值）就是“对齐手作样例”的那组：
    # 褶深 0.85、占空比 0.8、饱满度 0.25、外张 90°、big_power 1.0。
    shot("frill_default", dict(waves_big=12, waves_small=0, amp_small=0.0))

    # 三个预设各一张，确认预设也读起来是褶
    from mesh_generator import frill_presets
    for key, meta in frill_presets.PRESETS.items():
        shot(f"frill_preset_{key.lower()}", dict(meta['params']))

    print("RENDER_DONE")


main()
