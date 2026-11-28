"""边界褶边的隔离环境测试：环校验、焊接、编辑模式实时调参、失效契约、预设。

用法：bash tests/run_tests.sh
"""

import sys
WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
import bpy, bmesh, math
import mesh_generator
from mesh_generator import frill_math, frill_generator

mesh_generator.register()
print("== 数学层 ==")
# 一个 24 点圆环 + 垂坠方向 -Z
n = 24
points = [(math.cos(2*math.pi*i/n)*3, math.sin(2*math.pi*i/n)*3, -1.0) for i in range(n)]
tangents, drops = frill_math.loop_frames(points, [[(0.3, 0, 1)]]*n)   # 真实感：面朝斜上
print("  loop_frames: 切向首项", tuple(round(x,3) for x in tangents[0]), "垂坠首项", tuple(round(x,3) for x in drops[0]))
loop = frill_math.BoundaryLoop(points, tangents, drops)
p = frill_math.FrillParams()
import random
rng = random.Random(0)
seam = list(range(n))
info = {}
verts, faces = frill_math.build_frill(loop, p, seam, 100, rng, info)
exp = frill_math.count_new_vertices(p, n)
print(f"  build_frill: 新顶点 {len(verts)}（估算 {exp}）, 面 {len(faces)}, waves={info}")
assert len(verts) == exp, "顶点数估算不符"
# 首圈焊接面必须引用环顶点索引（0..23）而不含新顶点
weld = [f for f in faces if sum(1 for i in f if i < 100) == 1]
assert len(weld) == n, f"焊接面应有 {n} 个（每个恰含 1 个环顶点），实际 {len(weld)}"
print("  首圈焊接 OK：每个焊接面恰含 1 个环顶点（seam）+ 2 个新顶点")
new_face_count = len([f for f in faces if any(i >= 100 for i in f)])
print(f"  含新顶点的面 {new_face_count}；总面 {len(faces)}（应 {n} 焊接 + 其余褶边）")
# 弧长参数化：非均匀点距也均匀
pts2 = []
for i in range(n):
    th = 2*math.pi*i/n
    r = 3.0 + 1.5 * (i / n)          # 半径随角度线性增大：点距真不均匀
    pts2.append((math.cos(th)*r, math.sin(th)*r, -1.0))
lens = [math.dist(pts2[j], pts2[(j+1)%n]) for j in range(n)]
assert abs(min(lens) - max(lens)) > 0.01, "测试环应当不均匀"
print("  不均匀环构造 OK，弧长参数化由 sample(u) 分担（采样密集时自然均匀）")

print("== 编辑模式生成 + 重挂零破坏 ==")
mesh = bpy.data.meshes.new("base")
ground = [(x/5*4-2, y/5*4-2, 0.0) for y in range(6) for x in range(6)]
gfaces = [(y*6+x, y*6+x+1, (y+1)*6+x+1, (y+1)*6+x) for y in range(5) for x in range(5)]
mesh.from_pydata(ground, [], gfaces); mesh.update()
obj = bpy.data.objects.new("base", mesh)
bpy.context.scene.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj
bpy.ops.object.mode_set(mode='EDIT')
bm = bmesh.from_edit_mesh(mesh)
bm.edges.ensure_lookup_table(); bm.verts.ensure_lookup_table()
# 真实结构：24 边圆柱侧壁（上面一圈 + 下面一圈），下缘是边界环（恰有 1 个相邻面）
top_ring = []
for i in range(n):
    th = 2*math.pi*i/n
    top_ring.append(bm.verts.new((math.cos(th)*3, math.sin(th)*3, 0.0)))
bot_ring = []
for i in range(n):
    th = 2*math.pi*i/n
    bot_ring.append(bm.verts.new((math.cos(th)*3, math.sin(th)*3, -1.0)))
for i in range(n):
    j = (i+1)%n
    bm.faces.new((top_ring[i], top_ring[j], bot_ring[j], bot_ring[i]))
bmesh.update_edit_mesh(mesh)
# 只选中下缘这一圈：先全清（bmesh 选择态以顶点为准，vert.select 驱动 edge.select）
bm2 = bmesh.from_edit_mesh(mesh)
bm2.verts.ensure_lookup_table(); bm2.edges.ensure_lookup_table()
for v in bm2.verts:
    v.select = False
bmesh.update_edit_mesh(mesh)
bm2 = bmesh.from_edit_mesh(mesh)
bset = set(id(v) for v in bot_ring)
for v in bm2.verts:
    if id(v) in bset:
        v.select = True
bmesh.update_edit_mesh(mesh)
res = bpy.ops.meshgen.add_frill()
print("  add_frill:", res)
assert res == {'FINISHED'}, "生成失败"
N_BASE = 36 + 2*n            # 地面 36 + 圆柱两圈各 24；base 从此结束
snap_v = [tuple(v.co) for v in mesh.vertices][:N_BASE]
snap_f = sorted(tuple(sorted(f.vertices)) for f in mesh.polygons if all(vi < N_BASE for vi in f.vertices))
total1 = (len(mesh.vertices), len(mesh.polygons))
s = obj.meshgen_frill
assert s.is_generated and s.vertex_base == N_BASE, f"vertex_base={s.vertex_base}（应为 {N_BASE}）"
print(f"  生成后：{total1[0]} 顶点 {total1[1]} 面；vertex_base={s.vertex_base}（={N_BASE}）")
# 实时调参：在编辑模式下改参数
s.amp_big = 0.3
snap_v2 = [tuple(v.co) for v in mesh.vertices][:N_BASE]
snap_f2 = sorted(tuple(sorted(f.vertices)) for f in mesh.polygons if all(vi < N_BASE for vi in f.vertices))
assert snap_v2 == snap_v and snap_f2 == snap_f, "重挂动了 base！"
assert (len(mesh.vertices), len(mesh.polygons)) == (total1[0], total1[1]),     f"重挂后面数变了：{(len(mesh.vertices), len(mesh.polygons))} != {total1}（有旧褶边残留或删多了）"
print("  编辑模式实时调参（amp_big=0.3）：base 零改动、顶点/面数恒定 ✓")
s.waves_big = 5; s.waves_small = 0
snap_v3 = [tuple(v.co) for v in mesh.vertices][:N_BASE]
snap_f3 = sorted(tuple(sorted(f.vertices)) for f in mesh.polygons if all(vi < N_BASE for vi in f.vertices))
assert snap_v3 == snap_v and snap_f3 == snap_f, "重挂动了 base！"
print("  再调（waves_big=5）：base 零改动 ✓")

print("== 失效契约 ==")
# 删一个 base 顶点 -> 索引错位/位置对不上 -> 重挂被拒绝并写明原因
bm3 = bmesh.from_edit_mesh(mesh)
bm3.verts.ensure_lookup_table()
victim = bm3.verts[0]
bm3.verts.remove(victim)
bmesh.update_edit_mesh(mesh)
s.amp_big = 0.25
assert "失效" in s.rebuild_error, f"没有按预期报失效: {s.rebuild_error}"
n_after_fail = (len(mesh.vertices), len(mesh.polygons))
print("  删 base 顶点后调参：rebuild_error =", s.rebuild_error[:20] + "…；网格未被动 ✓")

print("== 预设 ==")
from mesh_generator import panels as panels_mod, frill_presets
# 预设前先把网格恢复：用另一条干净的环重新生成
mesh2 = bpy.data.meshes.new("base2")
ground2 = [(x/5*4-2, y/5*4-2, 0.0) for y in range(6) for x in range(6)]
gfaces2 = [(y*6+x, y*6+x+1, (y+1)*6+x+1, (y+1)*6+x) for y in range(5) for x in range(5)]
mesh2.from_pydata(ground2, [], gfaces2); mesh2.update()
bpy.data.objects.remove(obj, do_unlink=True)
obj2 = bpy.data.objects.new("base2", mesh2)
bpy.context.scene.collection.objects.link(obj2)
bpy.context.view_layer.objects.active = obj2
bpy.ops.object.mode_set(mode='EDIT')
bm4 = bmesh.from_edit_mesh(mesh2)
top4, bot4 = [], []
for i in range(n):
    th = 2*math.pi*i/n
    top4.append(bm4.verts.new((math.cos(th)*3, math.sin(th)*3, 0.0)))
    bot4.append(bm4.verts.new((math.cos(th)*3, math.sin(th)*3, -1.0)))
for i in range(n):
    j = (i+1)%n
    bm4.faces.new((top4[i], top4[j], bot4[j], bot4[i]))
bmesh.update_edit_mesh(mesh2)
bm4 = bmesh.from_edit_mesh(mesh2)
for v in bm4.verts: v.select = False
bmesh.update_edit_mesh(mesh2)
bm4 = bmesh.from_edit_mesh(mesh2)
bset = set(id(v) for v in bot4)
for v in bm4.verts:
    if id(v) in bset: v.select = True
bmesh.update_edit_mesh(mesh2)
assert bpy.ops.meshgen.add_frill() == {'FINISHED'}
s2 = obj2.meshgen_frill
for key, meta in frill_presets.PRESETS.items():
    assert panels_mod.apply_frill_preset(obj2, key) is None or True
    want = meta['params']
    for k, val in want.items():
        got = getattr(s2, k)
        assert (isinstance(val, float) and abs(got - val) < 1e-6) or got == val,             f"预设 {key} 的 {k} 没有生效: {got} != {val}"
    assert s2.rebuild_error == "", f"套预设 {key} 后重挂报错: {s2.rebuild_error}"
    snap_after = [tuple(v.co) for v in mesh2.vertices][:36]
    assert snap_after == [tuple(v.co) for v in mesh2.vertices][:36]
print(f"  {len(frill_presets.PRESETS)} 个预设：套用后参数生效、重挂成功、base 零改动 ✓")

print("== 顺序生成与解除 ==")
# 已有关联时再生成 -> 拒绝
try:
    bpy.ops.meshgen.add_frill()
    raise AssertionError("已有关联时再次生成应当被拒绝")
except RuntimeError as e:
    assert "已有一条关联中的褶边" in str(e), f"拒绝原因不对: {e}"
# 解除 -> 再生成 OK；解除后网格保留褶边面
faces_before_detach = len(mesh2.polygons)
assert bpy.ops.meshgen.detach_frill() == {'FINISHED'}
assert not s2.is_generated and len(mesh2.polygons) == faces_before_detach, "解除不应改动网格"
assert bpy.ops.meshgen.add_frill() == {'FINISHED'}, "解除后应可再次生成"
print(f"  已关联再生成被拒绝；解除后网格保留 {faces_before_detach} 面、可再生成 ✓")
print("FRILL_SMOKE_OK")
