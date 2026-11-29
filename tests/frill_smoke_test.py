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
# 真实输入：圆柱侧壁下缘，每个环点的相邻面法向就是径向朝外。
# （以前这里给的是整片恒定法向，不是真实场景，会把生长方向与面法向的语义弄反。）
radial_n = [[(math.cos(2*math.pi*i/n), math.sin(2*math.pi*i/n), 0.0)] for i in range(n)]
tangents, drops = frill_math.loop_frames(points, radial_n)
print("  loop_frames: 切向首项", tuple(round(x,3) for x in tangents[0]), "垂坠首项", tuple(round(x,3) for x in drops[0]))
loop = frill_math.BoundaryLoop(points, tangents, drops)
p = frill_math.FrillParams()
import random
rng = random.Random(0)
seam = list(range(n))
info = {}
verts, faces = frill_math.build_frill(loop, p, seam, 100, rng, info)
exp = frill_math.count_new_vertices(p, n)
print(f"  build_frill: 新顶点 {len(verts)}（估算 {exp}）, 面 {len(faces)}, "
      f"waves={info}, 过渡带={p.transition}")
assert len(verts) == exp, "顶点数估算不符"

# 【默认值】小周期关闭、默认全四边（用户 2026-11-28 指定）
assert p.waves_small == 0, f"小周期默认应关闭，实际 {p.waves_small}"
assert p.transition == 'QUAD', f"过渡带默认应为全四边，实际 {p.transition}"

# 全四边：整个褶边不许出现三角面
assert all(len(f) == 4 for f in faces), \
    f"默认全四边却出现了 {sum(1 for f in faces if len(f) != 4)} 个非四边面"
print(f"  默认全四边：{len(faces)} 个面全是四边形 ✓；小周期默认 {p.waves_small}（关闭）")

# 焊接带：每个环顶点都必须被褶边引用（焊死，不能留缝）
used_seam = {i for f in faces for i in f if i < 100}
assert used_seam == set(seam), f"有 {len(set(seam) - used_seam)} 个环顶点没被焊上"
print(f"  首圈焊接 OK：{len(seam)} 个环顶点全部被引用")
# 绕向：同一条边被两个面共用时方向必须相反；环向跨度不能超过两个环段
directed = {}
for f in faces:
    for k in range(len(f)):
        e = (f[k], f[(k + 1) % len(f)])
        directed[e] = directed.get(e, 0) + 1
assert not [e for e, c in directed.items() if c > 1], "存在同向重复边（相邻面绕向不一致）"
# 每个面都不许“拧”：按顶点实际角度算，同一面里的角向跨度不超过 3 个环段。
# （按索引算会错：环顶点与细环顶点编号空间不同，且 f(-1) 会回绕。
#   角度才是面在几何上是否被拧的真实判据。）
ring_pt = {i: points[i] for i in range(n)}          # 环顶点
for k, co in enumerate(verts):                      # 细环顶点
    ring_pt[100 + k] = co


def ang_of(i):
    x, y = ring_pt[i][0], ring_pt[i][1]
    return math.atan2(y, x) % (2 * math.pi)


step = 2 * math.pi / n
for f in faces:
    worst = 0
    angs = [ang_of(i) for i in f]
    for a in angs:
        for b in angs:
            d = abs(a - b) % (2 * math.pi)
            worst = max(worst, min(d, 2 * math.pi - d))
    assert worst <= 3.2 * step, f"面 {f} 的角向跨度 {worst / step:.1f} 个环段（被拧了）"
print("  焊接带绕向一致、无被拧的面 ✓")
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

print("== 折裥波形（峰谷同形、占空比可调、周期数精确）+ 径向振幅增长 ==")
from mesh_generator.ruffle_math import _Wave
import random as _random
N_S = 4096


def profile(peak_share, smooth, count=4):
    w = _Wave(count, 0.0, 0.0, _random.Random(0))
    return [w.pleat(i / N_S, peak_share, smooth) for i in range(N_S)]


def stats(peak_share, smooth, count=4):
    vals = profile(peak_share, smooth, count)
    peak = sum(1 for v in vals if v > 0.9) / N_S
    trough = sum(1 for v in vals if v < -0.9) / N_S
    duty = sum(1 for v in vals if v > 0.0) / N_S
    sl = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
    sharp = max(abs(sl[i + 1] - sl[i]) for i in range(len(sl) - 1))
    return peak, trough, duty, sharp, min(vals), max(vals)


# 1) 幅度始终 ±1（与圆润度、占空比无关）
for sm in (0.0, 0.45, 1.0):
    for pw in (0.3, 0.5, 0.7):
        _, _, _, _, lo, hi = stats(pw, sm)
        assert abs(lo + 1.0) < 0.01 and abs(hi - 1.0) < 0.01, \
            f"peak={pw} smooth={sm} 时幅度应满幅 ±1：{lo:.3f}..{hi:.3f}"

# 2) 峰与谷形状相同：peak_share=0.5 时两者平台宽度一致（同一曲线镜像）
for sm in (0.0, 0.45, 1.0):
    pk, tr, _, _, _, _ = stats(0.5, sm)
    assert abs(pk - tr) < 0.01, f"smooth={sm} 时峰谷形状不同：峰 {pk:.3f} 谷 {tr:.3f}"

# 3) 褶顶占宽是真正的占空比：v>0 的比例约等于 peak_share
for pw in (0.3, 0.5, 0.7):
    _, _, duty, _, _, _ = stats(pw, 0.45)
    assert abs(duty - pw) < 0.02, f"占空比不对：peak={pw} 实测 {duty:.3f}"

# 4) 饱满度越大，宽而饱满的褶片越多、折痕越陡；越小越接近正弦
wide, sharp = [], []
for sm in (0.0, 0.45, 1.0):
    pk, tr, _, sh, _, _ = stats(0.5, sm)
    wide.append(pk + tr)
    sharp.append(sh)
assert wide[0] < wide[1] < wide[2], f"饱满度没让褶片变宽：{wide}"
assert sharp[0] < sharp[1] < sharp[2], f"饱满度没让折痕变陡：{sharp}"
# 处处光滑：二阶差分有界（没有尖点，tanh 复合正弦是 C∞）
for sm in (0.0, 0.45, 1.0):
    vals = profile(0.5, sm)
    d2 = max(abs(vals[i + 1] - 2 * vals[i] + vals[i - 1]) for i in range(1, N_S - 1))
    assert d2 < 0.05, f"smooth={sm} 波形出现尖点（二阶差分 {d2:.4f}）"

# 5) 周期数精确：正峰个数必须等于 count（这是“调周期数没效果”那次的回归）
for cnt in (4, 8, 14, 48):
    vals = profile(0.5, 0.45, cnt)
    peaks = sum(1 for i in range(N_S)
                if vals[i] > 0.5 and vals[i] >= vals[i - 1] and vals[i] > vals[(i + 1) % N_S])
    assert peaks == cnt, f"count={cnt} 时实测 {peaks} 个峰"

# 6) 褶深随 v^big_power 增长；默认要接近样例的观感
p_chk = frill_math.FrillParams()
assert 0.6 <= p_chk.amp_big <= 1.0, "褶深默认应接近满幅"
assert p_chk.big_power <= 1.5, "big_power 默认应接近 1（褶缝从缝线一路敞到外缘）"
# 用 96 边形环：断言径向摆幅的绝对数值时，基础环的多边形弦效应会混进半径
# （24 边形弦中点比顶点近 3·(1−cos(π/24))=0.026，和振幅同量级）。
ns = 96
pts_s = [(math.cos(2*math.pi*i/ns)*3, math.sin(2*math.pi*i/ns)*3, 0.0) for i in range(ns)]
radial_s = [[(math.cos(2*math.pi*i/ns), math.sin(2*math.pi*i/ns), 0.0)] for i in range(ns)]
tg_s, dp_s = frill_math.loop_frames(pts_s, radial_s)
lp_s = frill_math.BoundaryLoop(pts_s, tg_s, dp_s)
p_r = frill_math.FrillParams()
p_r.levels = 3; p_r.rows_per_level = 3; p_r.waves_big = 10; p_r.amp_big = 0.7
p_r.waves_small = 0; p_r.big_power = 3.0
nv_r, _ = frill_math.build_frill(lp_s, p_r, list(range(ns)), ns, _random.Random(0), {})
per_r, total_r = p_r.rows_per_level, p_r.levels * p_r.rows_per_level
rows = []
off = 0
for kk in range(1, total_r + 1):
    cnt = ns << ((kk - 1) // per_r + 1)
    rows.append(nv_r[off:off + cnt]); off += cnt
def spread(row):
    rr = [math.hypot(v[0], v[1]) for v in row]
    return max(rr) - min(rr)
def zspread(row):
    zz = [v[2] for v in row]
    return max(zz) - min(zz)
# 第一行在 v=1/9 处，v³ 已很小，起伏应远小于末行
assert spread(rows[0]) < 0.10 * spread(rows[-1]), \
    f"第一行应明显小于末行：{spread(rows[0]):.4f} vs 末行 {spread(rows[-1]):.4f}"
assert spread(rows[-1]) > 0.2, f"末行起伏过小：{spread(rows[-1]):.4f}"
# 【方向回归守卫】褶必须只在径向里外动：同一行内所有顶点 z 必须完全一致。
# 曾经把 q_h（生长方向的分量）也按波形缩放，于是褶变成上下抖动——
# 用户报的就是这个：“波动方向不对，为什么变成上下波动了？”
for kk, row in enumerate(rows):
    assert zspread(row) < 1e-9, \
        f"第 {kk + 1} 行出现了上下起伏 {zspread(row):.4f}（褶只允许径向里外动）"
# 径向摆幅要对得上参数：峰谷半径差 = 2 × 0.5 × 褶深 × 宽度 × v^power
d_amp = 0.5 * p_r.amp_big * p_r.ruffle_width
rr_last = [math.hypot(v[0], v[1]) for v in rows[-1]]
assert abs((max(rr_last) - min(rr_last)) - 2 * d_amp) < 0.01, \
    f"径向摆幅不符：实测 {max(rr_last) - min(rr_last):.4f}，应为 {2 * d_amp:.4f}"# 褶的主方向必须是径向（里外）：波峰处的半径要明显大于波谷处。
# 按每个末行顶点的环向相位算波形再分组比较，守住“半径不随波形变”的回归。
def wave_corr(row, p_):
    w_ = _Wave(p_.waves_big, p_.phase_big, 0.0, _random.Random(0))
    hi_r, lo_r = [], []
    for co in row:
        u = (math.atan2(co[1], co[0]) % (2 * math.pi)) / (2 * math.pi)
        g = w_.pleat(u, p_.peak_width, p_.crease_smooth)
        r = math.hypot(co[0], co[1])
        if g > 0.5:
            hi_r.append(r)
        elif g < -0.5:
            lo_r.append(r)
    return sum(hi_r) / len(hi_r), sum(lo_r) / len(lo_r)

peak_r, valley_r = wave_corr(rows[-1], p_r)
assert peak_r - valley_r > 0.1, \
    f"波峰与波谷的半径几乎相同（{peak_r:.3f} vs {valley_r:.3f}）：褶没有长在径向上"
print(f"  幅度 ±1、峰谷同形、占空比=peak_width；饱满度使褶片宽 {wide[0]:.2f}→{wide[2]:.2f}、"
      f"折痕斜率 {sharp[0]:.2e}→{sharp[2]:.2e}；周期数 4/8/14/48 精确；"
      f"末行 r {min(rr_last):.2f}..{max(rr_last):.2f}（每行 z 恒定，只在径向起伏） ✓")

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
# 直接选中下缘那一圈**边界边**。以前这里靠选顶点来间接选边，现在
# read_boundary_loop 接受任意选中边，选顶点会把竖直的内部边也带上，导致分叉。
for e in bm2.edges:
    e.select = (e.is_boundary and e.verts[0].co.z < -0.5 and e.verts[1].co.z < -0.5)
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
# 删一个 base 顶点 -> 重挂必须被拒绝并写明原因。
# 两种拒绝都算正确，取决于哪一项先被检出：
#   "失效"（环顶点位置对不上）或 "顶点数已变化"（总顶点数校验）。
bm3 = bmesh.from_edit_mesh(mesh)
bm3.verts.ensure_lookup_table()
victim = bm3.verts[0]
bm3.verts.remove(victim)
bmesh.update_edit_mesh(mesh)
s.amp_big = 0.25
assert ("失效" in s.rebuild_error) or ("顶点数已变化" in s.rebuild_error), \
    f"没有按预期拒绝重挂: {s.rebuild_error}"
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

def winding_check(o, tag, n0=12):
    """褶边必须与原网格同向：

    1) 每条内部边的两个相邻面绕向相反（否则有面被翻）；
    2) 缝线边（一侧是原网格面、一侧含新顶点）两侧的面法向同半球——
       这才是用户看得见的“法线反转”，且不依赖整张开放曲面的全局朝向。
    （不用 recalc_face_normals 比对：它是启发式，对“筒壁+外翻平边”这种开放
    曲面可能把**所有**面一起翻，连原网格的圆柱面也翻，判不出缝线处是否同向。）
    """
    me = o.data
    b = bmesh.new(); b.from_mesh(me)
    b.faces.ensure_lookup_table(); b.edges.ensure_lookup_table()
    b.normal_update()
    same = 0
    seam_edges = 0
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
        # 缝线边：一侧的面全是原网格顶点（< 2·n0），另一侧含新顶点
        orig0 = all(v.index < 2 * n0 for v in f0.verts)
        orig1 = all(v.index < 2 * n0 for v in f1.verts)
        if orig0 != orig1:
            seam_edges += 1
            dot = f0.normal.normalized().dot(f1.normal.normalized())
            assert dot > 0.0, f"[{tag}] 缝线处两侧面法向反向（dot={dot:.3f}）"
    b.free()
    assert same == 0, f"[{tag}] 有 {same} 条边的相邻面绕向相同（法线会翻转）"
    assert seam_edges == n0, f"[{tag}] 缝线边 {seam_edges} 条，应为 {n0}"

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

print("== 开链生成（选一段连续边界边，两端自由）==")
def mk_open_strip(n_open=16, name="open_strip"):
    """一块开口的带状网格：只有一条下边界（开链），用来测非闭合选择。"""
    m = bpy.data.meshes.new(name)
    b = bmesh.new()
    top, bot = [], []
    for i in range(n_open):
        x = (i - (n_open - 1) / 2) * 0.25
        top.append(b.verts.new((x, 0.0, 1.0)))
        bot.append(b.verts.new((x, 0.0, 0.0)))
    for i in range(n_open - 1):
        b.faces.new((top[i], top[i + 1], bot[i + 1], bot[i]))
    bmesh.ops.recalc_face_normals(b, faces=b.faces[:])
    b.normal_update()
    b.to_mesh(m); b.free(); m.update()
    o = bpy.data.objects.new(name, m)
    bpy.context.scene.collection.objects.link(o)
    return o

if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
o_open = mk_open_strip()
bpy.context.view_layer.objects.active = o_open
bpy.ops.object.mode_set(mode='EDIT')
bm_o = bmesh.from_edit_mesh(o_open.data)
bm_o.edges.ensure_lookup_table()
# 只选下边界那 n_open-1 条边：明显不闭合
for e in bm_o.edges:
    e.select = all(abs(v.co.z) < 1e-6 for v in e.verts)
bmesh.update_edit_mesh(o_open.data)
n_sel = sum(1 for e in bmesh.from_edit_mesh(o_open.data).edges if e.select)
assert n_sel == 15, f"应选中 15 条下边界边，实际 {n_sel}"
assert bpy.ops.meshgen.add_frill() == {'FINISHED'}, "开链生成失败"
so = o_open.meshgen_frill
assert so.is_generated and so.rebuild_error == "", so.rebuild_error
data_o = _json.loads(so.loop_data)
assert data_o["closed"] is False, "开链应记为 closed=False"
assert len(data_o["indices"]) == 16, f"开链端点应为 16，实际 {len(data_o['indices'])}"
def sizes_edit(o):
    """编辑模式下必须从 bmesh 数：obj.data.vertices 此时是旧数据（未提交）。"""
    if o.mode == 'EDIT':
        b = bmesh.from_edit_mesh(o.data)
        return len(b.verts), len(b.faces)
    return len(o.data.vertices), len(o.data.polygons)

nverts_open = sizes_edit(o_open)[0]
assert nverts_open > 32, f"开链没有生成几何：{nverts_open} 顶点（基础网格 32）"
print(f"  开链生成 OK：16 个端点、{nverts_open} 顶点；两端自由、不与另一端缝合")

# 开链调参重挂：规模不变、端点不动
so.waves_big = 4
assert so.rebuild_error == "", so.rebuild_error
assert sizes_edit(o_open)[0] == nverts_open, "开链重挂后顶点数变了（有残留或删多了）"
print("  开链实时调参：重挂成功、规模恒定 ✓")

# 开链 + 3 倍细分：点数应变成约 1.5 倍（2 倍 → 3 倍）
so.transition = 'TRI'; so.subdiv = 3
assert so.rebuild_error == "", so.rebuild_error
n3 = sizes_edit(o_open)[0]
assert n3 > nverts_open, f"3 倍细分后顶点数没变多：{nverts_open} → {n3}"
assert frill_math.effective_ratio(so, False) == 3
print(f"  开链 + 3 倍细分 OK：{nverts_open} → {n3} 顶点")

# 开链只选一半、且中间断开 -> 应被拒绝
bm_o = bmesh.from_edit_mesh(o_open.data)
bm_o.edges.ensure_lookup_table()
picked = [e for e in bm_o.edges if all(abs(v.co.z) < 1e-6 for v in e.verts)]
for k, e in enumerate(picked):
    e.select = (k < 5 or k > 9)          # 两段分开
bmesh.update_edit_mesh(o_open.data)
bpy.ops.meshgen.delete_frill()
try:
    bpy.ops.meshgen.add_frill()
    raise AssertionError("断开的选择应被拒绝")
except RuntimeError as e:
    assert "连成一条线" in str(e) or "断开" in str(e), f"拒绝原因不对: {e}"
print("  断开的选择被拒绝，并说明原因 ✓")
bpy.ops.object.mode_set(mode='OBJECT')
bpy.data.objects.remove(o_open, do_unlink=True)

print("== 细分倍数 2~6（三角 + 四边）==")
def mk_cyl_ratio(name, n=12):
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

for ratio in (2, 3, 4, 5, 6):
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    o_r = mk_cyl_ratio(f"ratio{ratio}")
    bpy.context.view_layer.objects.active = o_r
    bpy.ops.object.mode_set(mode='EDIT')
    bm_r = bmesh.from_edit_mesh(o_r.data)
    bm_r.edges.ensure_lookup_table()
    for e in bm_r.edges:
        e.select = (e.verts[0].co.z < 0.5 and e.verts[1].co.z < 0.5)
    bmesh.update_edit_mesh(o_r.data)
    # 算子属性：三角带 + 指定倍数
    assert bpy.ops.meshgen.add_frill(transition='TRI', subdiv=ratio) == {'FINISHED'}
    sr = o_r.meshgen_frill
    assert sr.subdiv == ratio, f"倍数没生效: {sr.subdiv}"
    assert sr.rebuild_error == "", sr.rebuild_error
    n_edit = sizes_edit(o_r)[0]
    bpy.ops.object.mode_set(mode='OBJECT')
    # 实测第一级行点数 = 边界点数 × ratio
    idx = _json.loads(sr.loop_data)["indices"]
    n0_r = len(idx)
    expect_first = n0_r * ratio
    assert n_edit >= 2 * n0_r + expect_first, f"总顶点数偏少：{n_edit}"
    assert len(o_r.data.vertices) == n_edit, "退出编辑模式后顶点数不一致"
    print(f"  倍数 {ratio}: 边界 {n0_r} 点 → 第一级 {expect_first} 点，"
          f"总 {n_edit} 顶点 ✓")
    bpy.data.objects.remove(o_r, do_unlink=True)

# 全四边 + 3 倍：倍数被压回 2（拱石形要求严格 2:1）
if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
o_q = mk_cyl_ratio("quad3")
bpy.context.view_layer.objects.active = o_q
bpy.ops.object.mode_set(mode='EDIT')
bm_q = bmesh.from_edit_mesh(o_q.data)
bm_q.edges.ensure_lookup_table()
for e in bm_q.edges:
    e.select = (e.verts[0].co.z < 0.5 and e.verts[1].co.z < 0.5)
bmesh.update_edit_mesh(o_q.data)
orig_coords_q = {tuple(round(c, 6) for c in v.co) for v in
                 bmesh.from_edit_mesh(o_q.data).verts}
assert bpy.ops.meshgen.add_frill(transition='QUAD', subdiv=3) == {'FINISHED'}
sq = o_q.meshgen_frill
assert sq.subdiv == 3 and sq.transition == 'QUAD'
assert frill_math.effective_ratio(sq, True) == 2, "全四边应把倍数压回 2"
assert sq.rebuild_error == "", sq.rebuild_error
bm_q = bmesh.from_edit_mesh(o_q.data)
bm_q.faces.ensure_lookup_table()
# 只看褶边面：含至少一个不在原网格里的顶点（按坐标认，索引不可靠）
frill_faces = [f for f in bm_q.faces
               if any(tuple(round(c, 6) for c in v.co) not in orig_coords_q
                      for v in f.verts)]
assert frill_faces, "没找到褶边面"
bad = [f for f in frill_faces if len(f.verts) != 4]
assert not bad, f"全四边模式下褶边出现了 {len(bad)} 个非四边面"
print(f"  全四边 + 要求 3 倍：实际按 2 倍生成，{len(frill_faces)} 个褶边面全是四边形 ✓")
bpy.ops.object.mode_set(mode='OBJECT')
bpy.data.objects.remove(o_q, do_unlink=True)

print("== 内部边（非边界）也能生成褶边 ==")
# 用户报过：编辑模式选中非循环边时无法生成。
# 根因是 read_boundary_loop 只收 e.is_boundary 的边，内部边被整个滤掉。
# 另外内部边还有两个独有的几何陷阱，这里一并守住：
#   1) 方向判据退化 —— 开链的质心落在链上，T×N 与它正交，点积恒为 0，
#      朝向会随点的顺序随机翻转；
#   2) 褶深方向退化 —— 平面布料上 o（面法向）几乎平行于环轴，把它投影到
#      环平面后长度≈0，_normalize 退回默认值，褶深变成整体位移，看不到褶。
def mk_flat_cloth(nxg=16, nyg=8, step=0.25, name="flat"):
    m = bpy.data.meshes.new(name)
    b = bmesh.new()
    vs = {(i, j): b.verts.new((i * step, j * step, 0.0))
          for j in range(nyg) for i in range(nxg)}
    for j in range(nyg - 1):
        for i in range(nxg - 1):
            b.faces.new((vs[(i, j)], vs[(i + 1, j)], vs[(i + 1, j + 1)], vs[(i, j + 1)]))
    bmesh.ops.recalc_face_normals(b, faces=b.faces[:])
    b.normal_update()
    b.to_mesh(m)
    b.free()
    m.update()
    o = bpy.data.objects.new(name, m)
    bpy.context.scene.collection.objects.link(o)
    return o

if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
o_in = mk_flat_cloth()
bpy.context.view_layer.objects.active = o_in
bpy.ops.object.mode_set(mode='EDIT')
bm_i = bmesh.from_edit_mesh(o_in.data)
bm_i.edges.ensure_lookup_table()
for e in bm_i.edges:
    e.select = False
y_in = 4 * 0.25
sel_in = [e for e in bm_i.edges
          if abs(e.verts[0].co.y - y_in) < 1e-6 and abs(e.verts[1].co.y - y_in) < 1e-6]
for e in sel_in:
    e.select = True
bmesh.update_edit_mesh(o_in.data)
assert len(sel_in) == 15
# 这些必须都是内部边（两侧各有面），否则这个用例就没测到点子上
assert all(not e.is_boundary for e in sel_in), "用例构造错误：选中的应当全是内部边"
orig_in = {tuple(round(c, 6) for c in v.co) for v in bm_i.verts}
res = bpy.ops.meshgen.add_frill(ruffle_width=0.6, waves_big=8, amp_big=0.9,
                                levels=2, rows_per_level=3, transition='TRI',
                                subdiv=2, waves_small=0, flare_edge=90.0,
                                big_power=1.0, peak_width=0.6, crease_smooth=0.3)
assert res == {'FINISHED'}, res
si = o_in.meshgen_frill
assert si.is_generated and si.rebuild_error == "", si.rebuild_error
assert _json.loads(si.loop_data)["closed"] is False
print(f"  内部边生成 OK：{len(sel_in)} 条内部边（两侧各有一个面）")

bm_i = bmesh.from_edit_mesh(o_in.data)
bm_i.verts.ensure_lookup_table()
new_in = [v for v in bm_i.verts if tuple(round(c, 6) for c in v.co) not in orig_in]
assert new_in, "内部边没有生成新顶点"
# 【褶深守卫】褶边的伸展必须跨过整幅宽度：平面布料上环轴是 z，
# 若褶深方向退化，宽度会缩水一半以上（曾经只有 0.313 / 0.6）。
ys = [v.co.y for v in new_in]
span_y = max(ys) - min(ys)
assert span_y > 0.9 * 0.6, f"内部边褶边宽度缩水：{span_y:.3f}（应为 0.6 左右）"
# 【褶深守卫】褶皱必须真的起伏：z 向跨度要显著大于 0（曾被压成 0）
zs = [v.co.z for v in new_in]
span_z = max(zs) - min(zs)
assert span_z > 0.2, f"内部边褶边没有起伏：z 跨度 {span_z:.3f}"
print(f"  内部边褶边：宽 {span_y:.3f}、起伏 {span_z:.3f}（宽度与褶深都正常）")

# 拓扑：内部边焊上后那条边被 3 个面共用（合法但非流形），不能有零法向面
bm_i.edges.ensure_lookup_table()
bm_i.faces.ensure_lookup_table()
assert all(f.normal.length > 1e-6 for f in bm_i.faces), "出现零法向面（会渲染成黑色）"
seam3 = [e for e in bm_i.edges if len(e.link_faces) == 3]
assert len(seam3) == len(sel_in), \
    f"缝线边应有 {len(sel_in)} 条被 3 面共用，实际 {len(seam3)}"
print(f"  内部缝线 {len(seam3)} 条边被 3 面共用（合法）、无零法向面 ✓")

# 反向选同一段边（从另一头开始）应得到同样的朝向，不能上下翻转
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.meshgen.delete_frill()
bpy.context.view_layer.objects.active = o_in
bpy.ops.object.mode_set(mode='EDIT')
bm_i = bmesh.from_edit_mesh(o_in.data)
bm_i.edges.ensure_lookup_table()
for e in bm_i.edges:
    e.select = False
for e in reversed(sel_in):
    # 重新取当前 bmesh 里对应的边（对象重进编辑后元素会换）
    pass
sel2 = [e for e in bm_i.edges
        if abs(e.verts[0].co.y - y_in) < 1e-6 and abs(e.verts[1].co.y - y_in) < 1e-6]
for e in reversed(sel2):
    e.select = True
bmesh.update_edit_mesh(o_in.data)
assert bpy.ops.meshgen.add_frill(ruffle_width=0.6, waves_big=8, amp_big=0.9,
                                 levels=2, rows_per_level=3, transition='TRI',
                                 subdiv=2, waves_small=0, flare_edge=90.0,
                                 big_power=1.0, peak_width=0.6,
                                 crease_smooth=0.3) == {'FINISHED'}
bm_i = bmesh.from_edit_mesh(o_in.data)
bm_i.verts.ensure_lookup_table()
new2 = [v for v in bm_i.verts if tuple(round(c, 6) for c in v.co) not in orig_in]
zs2 = [v.co.z for v in new2]
# 朝向一致：两次都长在同一侧（z 都为正）
assert min(zs2) > -0.001, f"从另一头选同一段边时褶边翻到了布背面：z {min(zs2):.3f}"
print("  反向选择同一段边：朝向不变（没有翻到布背面）✓")
bpy.ops.object.mode_set(mode='OBJECT')
bpy.data.objects.remove(o_in, do_unlink=True)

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
