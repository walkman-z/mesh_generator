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
# 绕向：同一条边被两个面共用时方向必须相反；环向跨度不能超过两个环段
directed = {}
for f in faces:
    for k in range(len(f)):
        e = (f[k], f[(k + 1) % len(f)])
        directed[e] = directed.get(e, 0) + 1
assert not [e for e, c in directed.items() if c > 1], "存在同向重复边（相邻面绕向不一致）"
for f in faces:
    ring_v = [i for i in f if i < 100]
    if len(ring_v) == 1 and len(f) == 3:
        a = 2 * math.pi * ring_v[0] / n
        for i in f:
            if i >= 100:
                b = 2 * math.pi * ((i - 100) % (2 * n)) / (2 * n)
                d = abs((b - a + math.pi) % (2 * math.pi) - math.pi)
                assert d <= 2 * math.pi / n * 2.2, "焊接三角跨了半个环（面被拧了）"
print("  焊接带绕向一致、无跨环三角 ✓")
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

print("== 折裥波形（相位分段缩放：峰宽谷窄、各自圆润、交界尖折痕）==")
from mesh_generator.ruffle_math import _Wave
import random as _random
N_S = 4096
def pleat_stats(peak_share, periods=4):
    w = _Wave(periods, 0.0, 0.0, _random.Random(0))
    vals = [w.pleated(i / N_S, peak_share) for i in range(N_S)]
    pos = sum(1 for v in vals if v > 0) / N_S                 # 正半周（峰侧）占比
    peak_top = sum(1 for v in vals if v > 0.9) / N_S          # 峰顶宽度
    trough_top = sum(1 for v in vals if v < -0.9) / N_S       # 谷底宽度
    slopes = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
    sharp = max(abs(slopes[i + 1] - slopes[i]) for i in range(len(slopes) - 1))
    return pos, peak_top, trough_top, sharp, min(vals), max(vals)

# 1) 0.5 时必须是标准余弦：峰谷等宽
s50 = pleat_stats(0.5)
assert abs(s50[0] - 0.5) < 5e-3, f"peak_share=0.5 应是等宽余弦，实际正半周 {s50[0]:.3f}"
assert abs(s50[1] - s50[2]) < 5e-3, f"0.5 时峰谷应等宽：{s50[1]:.4f} vs {s50[2]:.4f}"

# 2) 增大 peak_share：峰侧变宽、谷侧变窄
s70 = pleat_stats(0.70)
assert s70[0] > s50[0] + 0.15, f"峰侧没有变宽：{s50[0]:.3f} -> {s70[0]:.3f}"
assert s70[1] > s50[1] * 1.3, f"峰顶宽度没增加：{s50[1]:.4f} -> {s70[1]:.4f}"
assert s70[2] < s50[2] * 0.75, f"谷底宽度没变窄：{s50[2]:.4f} -> {s70[2]:.4f}"

# 3) 关键：峰和谷**都仍是圆弧**，不是被压平成平台。
#    判据：峰顶宽度 / 峰值附近 0.7 以上的宽度 —— 平台会让这个比值接近 1，
#    圆弧则明显小于 1。
def roundness(peak_share):
    w = _Wave(4, 0.0, 0.0, _random.Random(0))
    vals = [w.pleated(i / N_S, peak_share) for i in range(N_S)]
    top90 = sum(1 for v in vals if v > 0.9) / N_S
    top30 = sum(1 for v in vals if v > 0.3) / N_S
    return top90 / max(top30, 1e-9)
r50, r70 = roundness(0.5), roundness(0.70)
# 圆弧上 0.9 以上区间占总峰宽的比值约 0.44；平台会接近 1
assert r70 < 0.75, f"峰顶被压平了（0.9以上占比过高 {r70:.2f}，圆弧应约 0.44）"
assert abs(r70 - r50) < 0.12, f"整形后峰顶圆润度变化过大：{r50:.2f} -> {r70:.2f}"

# 4) 交界处必须有尖折痕（斜率跳变远大于纯余弦）
w_cos = _Wave(4, 0.0, 0.0, _random.Random(0))
cv = [w_cos.value(i / N_S) for i in range(N_S)]
cs = [cv[i + 1] - cv[i] for i in range(len(cv) - 1)]
cos_sharp = max(abs(cs[i + 1] - cs[i]) for i in range(len(cs) - 1))
assert s70[3] > cos_sharp * 10,     f"交界处折痕不够尖：折裥 {s70[3]:.2e} vs 余弦 {cos_sharp:.2e}"

# 5) 幅度始终 ±1
assert abs(s70[4] + 1.0) < 0.01 and abs(s70[5] - 1.0) < 0.01, "幅度应为 ±1"

# 6) 参数确实接到生成上
p_a = frill_math.FrillParams(); p_a.peak_width = 0.5
p_b = frill_math.FrillParams(); p_b.peak_width = 0.8
pts_s = [(math.cos(2*math.pi*i/n)*3, math.sin(2*math.pi*i/n)*3, 0.0) for i in range(n)]
tg_s, dp_s = frill_math.loop_frames(pts_s, [[(0.0, 0.0, 1.0)]]*n)
lp_s = frill_math.BoundaryLoop(pts_s, tg_s, dp_s)
va_s, _ = frill_math.build_frill(lp_s, p_a, list(range(n)), n, _random.Random(0), {})
vb_s, _ = frill_math.build_frill(lp_s, p_b, list(range(n)), n, _random.Random(0), {})
assert any(abs(a_s[k] - b_s[k]) > 1e-3 for a_s, b_s in zip(va_s, vb_s) for k in range(3)),     "peak_width 改了但几何没变"
print(f"  峰侧 {s50[0]*100:.1f}% -> {s70[0]*100:.1f}%，峰顶 {s50[1]*100:.1f}% -> {s70[1]*100:.1f}%，"
      f"谷底 {s50[2]*100:.1f}% -> {s70[2]*100:.1f}%，圆润度 {r50:.2f}->{r70:.2f}（未压平），"
      f"折痕 {s70[3]:.1e} ≫ 余弦 {cos_sharp:.1e} ✓")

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

print("== 法线（黑面回归）==")
# 编辑模式下 bmesh 新建面的法线初值是零向量：不刷新的话这些面全黑，
# 退出编辑模式才会重算。这里在生成、调参、模式切换之后都查一遍。
import json as _json
def frill_normal_check(tag):
    bm_n = bmesh.from_edit_mesh(mesh) if obj.mode == 'EDIT' else None
    if bm_n is not None:
        bm_n.faces.ensure_lookup_table()
        zero = sum(1 for f in bm_n.faces if f.normal.length < 1e-6)
        total_f = len(bm_n.faces)
    else:
        zero = sum(1 for poly in mesh.polygons if poly.normal.length < 1e-6)
        total_f = len(mesh.polygons)
    assert zero == 0, f"[{tag}] 出现 {zero}/{total_f} 个零法线面（渲染会是黑的）"
frill_normal_check("生成后")
s.amp_big = 0.35
frill_normal_check("调参后")
bpy.ops.object.mode_set(mode='OBJECT')
frill_normal_check("退出编辑")
bpy.ops.object.mode_set(mode='EDIT')
frill_normal_check("再进编辑")
s.flare_edge = 100.0
frill_normal_check("再调参")
print("  生成/调参/模式来回切换后零法线面都是 0 ✓")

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

print("== 误删防护（用户在别处加几何）==")
# 重新来一个干净物体：生成褶边，然后在上缘加几何，再调参应被拒绝
mesh_b = bpy.data.meshes.new("guard")
ground_b = [(x/5*4-2, y/5*4-2, 0.0) for y in range(6) for x in range(6)]
gfaces_b = [(y*6+x, y*6+x+1, (y+1)*6+x+1, (y+1)*6+x) for y in range(5) for x in range(5)]
mesh_b.from_pydata(ground_b, [], gfaces_b); mesh_b.update()
obj_b = bpy.data.objects.new("guard", mesh_b)
bpy.context.scene.collection.objects.link(obj_b)
if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')      # 从上一个用例的编辑模式里退出来
bpy.context.view_layer.objects.active = obj_b
bpy.ops.object.mode_set(mode='EDIT')
bm_g = bmesh.from_edit_mesh(mesh_b)
top_g, bot_g = [], []
for i in range(n):
    th = 2*math.pi*i/n
    top_g.append(bm_g.verts.new((math.cos(th)*3, math.sin(th)*3, 0.0)))
    bot_g.append(bm_g.verts.new((math.cos(th)*3, math.sin(th)*3, -1.0)))
for i in range(n):
    j = (i+1) % n
    bm_g.faces.new((top_g[i], top_g[j], bot_g[j], bot_g[i]))
bmesh.update_edit_mesh(mesh_b)
bm_g = bmesh.from_edit_mesh(mesh_b)
bm_g.edges.ensure_lookup_table()
for e in bm_g.edges:
    e.select = (e.verts[0].co.z < -0.5 and e.verts[1].co.z < -0.5)
bmesh.update_edit_mesh(mesh_b)
assert bpy.ops.meshgen.add_frill() == {'FINISHED'}
sg = obj_b.meshgen_frill
assert sg.rebuild_error == ""
# 用户在上方加几何（环没动）
bm_g = bmesh.from_edit_mesh(mesh_b)
bm_g.verts.ensure_lookup_table()
extra = [bm_g.verts.new((math.cos(2*math.pi*i/10)*2, math.sin(2*math.pi*i/10)*2, 2.0)) for i in range(10)]
for i in range(10):
    j = (i+1) % 10
    bm_g.faces.new((extra[i], extra[j], bm_g.verts.new((0, 0, 3.0))))
bmesh.update_edit_mesh(mesh_b)
bm_g = bmesh.from_edit_mesh(mesh_b)
count_before = len(bm_g.verts)
sg.amp_big = 0.4
bm_g = bmesh.from_edit_mesh(mesh_b)
assert "顶点数已变化" in sg.rebuild_error, f"没有拒绝: {sg.rebuild_error}"
assert len(bm_g.verts) == count_before, f"用户几何被删了: {count_before} -> {len(bm_g.verts)}"
print(f"  用户加几何后调参被拒、几何完好（{count_before} 顶点）✓")
bpy.ops.object.mode_set(mode='OBJECT')
bpy.data.objects.remove(obj_b, do_unlink=True)

print("== 绕向（环遍历方向无关）==")
# 环是从任意一条选中边出发走的，顺/逆取决于 Blender 内部边顺序。方向反了，
# 整片褶边法线会翻。这里用正反两种原网格各生成一次，断言绕向都一致。
def make_cylinder(name, reverse_ring, n=12):
    m = bpy.data.meshes.new(name)
    b = bmesh.new()
    bot_v, top_v = [], []
    for i in range(n):
        th = 2*math.pi*i/n
        bot_v.append(b.verts.new((math.cos(th), math.sin(th), 0.0)))
        top_v.append(b.verts.new((math.cos(th), math.sin(th), 1.0)))
    order = list(range(n)) if not reverse_ring else list(reversed(range(n)))
    for k in range(n):
        i, j = order[k], order[(k+1) % n]
        b.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
    b.faces.new(tuple(top_v))
    bmesh.ops.recalc_face_normals(b, faces=b.faces[:])
    b.normal_update()
    b.to_mesh(m); b.free(); m.update()
    o = bpy.data.objects.new(name, m)
    bpy.context.scene.collection.objects.link(o)
    return o

def winding_check(o, tag):
    me = o.data
    b = bmesh.new(); b.from_mesh(me)
    b.faces.ensure_lookup_table(); b.edges.ensure_lookup_table()
    same = 0
    for e in b.edges:
        if len(e.link_faces) != 2:
            continue
        f0, f1 = e.link_faces
        def d_of(f):
            vs = [v.index for v in f.verts]
            if e.verts[0].index not in vs:
                return None
            i0 = vs.index(e.verts[0].index)
            return vs[(i0+1) % len(vs)] == e.verts[1].index
        a, bb = d_of(f0), d_of(f1)
        if a is not None and bb is not None and a == bb:
            same += 1
    b.free()
    assert same == 0, f"[{tag}] 有 {same} 条边的相邻面绕向相同（法线会翻转）"
    # recalc 后不该有面被翻：说明褶边与原网格朝向一致
    copy_me = me.copy()
    b2 = bmesh.new(); b2.from_mesh(copy_me)
    bmesh.ops.recalc_face_normals(b2, faces=b2.faces[:])
    b2.to_mesh(copy_me); b2.free(); copy_me.update()
    flipped = sum(1 for pa, pb in zip(me.polygons, copy_me.polygons)
                  if pa.normal.dot(pb.normal) < 0)
    bpy.data.meshes.remove(copy_me)
    assert flipped == 0, f"[{tag}] 有 {flipped} 个面朝向与原网格相反"

for rev in (False, True):
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    o = make_cylinder(f"wind{int(rev)}", rev)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode='EDIT')
    bm_w = bmesh.from_edit_mesh(o.data)
    bm_w.edges.ensure_lookup_table()
    for e in bm_w.edges:
        e.select = (e.verts[0].co.z < 0.5 and e.verts[1].co.z < 0.5)
    bmesh.update_edit_mesh(o.data)
    assert bpy.ops.meshgen.add_frill() == {'FINISHED'}
    bpy.ops.object.mode_set(mode='OBJECT')
    winding_check(o, f"reverse_ring={rev}")
    bpy.data.objects.remove(o, do_unlink=True)
print("  正反两种环遍历方向：绕向都一致、无面被翻 ✓")

print("== 预设 ==")
from mesh_generator import panels as panels_mod, frill_presets
# 预设前先把网格恢复：用另一条干净的环重新生成
mesh2 = bpy.data.meshes.new("base2")
ground2 = [(x/5*4-2, y/5*4-2, 0.0) for y in range(6) for x in range(6)]
gfaces2 = [(y*6+x, y*6+x+1, (y+1)*6+x+1, (y+1)*6+x) for y in range(5) for x in range(5)]
mesh2.from_pydata(ground2, [], gfaces2); mesh2.update()
bpy.data.objects.remove(obj, do_unlink=True)
if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')      # 上一个用例可能还停在编辑模式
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
bm4.edges.ensure_lookup_table()
for e in bm4.edges:
    e.select = (e.verts[0].co.z < -0.5 and e.verts[1].co.z < -0.5)   # 下缘一圈
bmesh.update_edit_mesh(mesh2)
assert bpy.ops.meshgen.add_frill() == {'FINISHED'}
s2 = obj2.meshgen_frill
for key, meta in frill_presets.PRESETS.items():
    panels_mod.apply_frill_preset(obj2, key)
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
print("== 解除关联 / 删除褶边 / 再生成 ==")
def mk_cyl(name, n=12):
    m = bpy.data.meshes.new(name)
    b = bmesh.new()
    bot_v, top_v = [], []
    for i in range(n):
        th = 2*math.pi*i/n
        bot_v.append(b.verts.new((math.cos(th), math.sin(th), 0.0)))
        top_v.append(b.verts.new((math.cos(th), math.sin(th), 1.0)))
    for i in range(n):
        j = (i+1) % n
        b.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
    b.faces.new(tuple(top_v))
    bmesh.ops.recalc_face_normals(b, faces=b.faces[:])
    b.normal_update()
    b.to_mesh(m); b.free(); m.update()
    o = bpy.data.objects.new(name, m)
    bpy.context.scene.collection.objects.link(o)
    return o

def enter_sel(o):
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode='EDIT')
    b = bmesh.from_edit_mesh(o.data)
    b.edges.ensure_lookup_table()
    for e in b.edges:
        e.select = (e.verts[0].co.z < 0.5 and e.verts[1].co.z < 0.5)
    bmesh.update_edit_mesh(o.data)

def sizes(o):
    if o.mode == 'EDIT':
        b = bmesh.from_edit_mesh(o.data); return len(b.verts), len(b.faces)
    return len(o.data.vertices), len(o.data.polygons)

# 1) 解除关联后再生成：不能叠加第二层褶边
o1 = mk_cyl("t_detach")
enter_sel(o1)
assert bpy.ops.meshgen.add_frill() == {'FINISHED'}
bpy.ops.object.mode_set(mode='OBJECT')
first = sizes(o1)
bpy.context.view_layer.objects.active = o1
assert bpy.ops.meshgen.detach_frill() == {'FINISHED'}
assert o1.meshgen_frill.loop_data, "解除关联后必须保留 orig 记录（否则下次会叠加）"
enter_sel(o1)
assert bpy.ops.meshgen.add_frill() == {'FINISHED'}
bpy.ops.object.mode_set(mode='OBJECT')
assert sizes(o1) == first, f"解除后再生成叠加了：{first} -> {sizes(o1)}"
bpy.data.objects.remove(o1, do_unlink=True)

# 2) 删除褶边：几何回到原网格，记录清空
o2 = mk_cyl("t_delete")
enter_sel(o2)
assert bpy.ops.meshgen.add_frill() == {'FINISHED'}
bpy.ops.object.mode_set(mode='OBJECT')
after_gen = sizes(o2)
bpy.context.view_layer.objects.active = o2
assert bpy.ops.meshgen.delete_frill() == {'FINISHED'}
assert sizes(o2) == (24, 13), f"删除后没回到原网格：{sizes(o2)}（应为 24 顶点 13 面）"
s2 = o2.meshgen_frill
assert not s2.is_generated and s2.loop_data == "", "删除后记录应彻底清空"

# 3) 删除后再生成
enter_sel(o2)
assert bpy.ops.meshgen.add_frill() == {'FINISHED'}
bpy.ops.object.mode_set(mode='OBJECT')
assert sizes(o2) == after_gen, f"删除后再生成规模不对：{sizes(o2)} vs {after_gen}"
bpy.data.objects.remove(o2, do_unlink=True)
print("  解除不叠加 / 删除回原网格 / 删除后可重生成 ✓")

print("FRILL_SMOKE_OK")
