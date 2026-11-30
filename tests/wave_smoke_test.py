"""波浪化的隔离环境测试：波形数值、对称/单边、环形首尾、实时调参、固定与恢复。

用法：bash tests/run_tests.sh
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
import json
import math

import bmesh  # noqa: E402
import bpy  # noqa: E402
import mesh_generator  # noqa: E402
from mesh_generator import wave_generator, wave_math  # noqa: E402

mesh_generator.register()


def make_strip(n=36, width=2.0, height=2.0, name="strip"):
    """一块平直布带：上排边在 z=height（缝线，不动），下排边在 z=0（要波浪化）。"""
    me = bpy.data.meshes.new(name)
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
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def select_lower(o):
    """进入编辑模式，选中下排那一圈边（z≈0）。"""
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(o.data)
    bm.edges.ensure_lookup_table()
    for e in bm.edges:
        e.select = all(abs(v.co.z) < 1e-6 for v in e.verts)
    bmesh.update_edit_mesh(o.data)


def lower_ys(o):
    """读下排（z≈0）的 y 坐标，按 x 排序。"""
    bm = bmesh.from_edit_mesh(o.data) if o.mode == 'EDIT' else bmesh.new()
    in_edit = o.mode == 'EDIT'
    if not in_edit:
        bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    vs = [v for v in bm.verts if abs(v.co.z) < 1e-6]
    vs.sort(key=lambda v: v.co.x)
    ys = [v.co.y for v in vs]
    if not in_edit:
        bm.free()
    return ys


def upper_zs(o):
    """读上排（z≈height）的坐标，确认没被动过。"""
    bm = bmesh.from_edit_mesh(o.data) if o.mode == 'EDIT' else bmesh.new()
    in_edit = o.mode == 'EDIT'
    if not in_edit:
        bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    zs = [tuple(v.co) for v in bm.verts if v.co.z > 1e-6]
    if not in_edit:
        bm.free()
    return zs


print("== 数学层 ==")
p = wave_math.WaveParams()
p.count = 4
p.amplitude = 1.0
p.peak_width = 0.5
p.smooth = 0.0
offs = wave_math.offsets(400, p, closed=True)
assert abs(max(offs) - 1.0) < 0.01 and abs(min(offs) + 1.0) < 0.01, \
    f"对称模式应满幅 ±1：{min(offs):.3f}..{max(offs):.3f}"
print(f"  对称：满幅 {min(offs):.2f}..{max(offs):.2f}")

p.one_side = True
offs1 = wave_math.offsets(400, p, closed=True)
assert min(offs1) > -1e-9, "单边模式不该有负值"
assert abs(max(offs1) - 1.0) < 0.01, f"单边应到 +1：{max(offs1):.3f}"
print(f"  单边：只用正侧 {min(offs1):.3f}..{max(offs1):.3f}")

p.flip = True
offs_f = wave_math.offsets(400, p, closed=True)
assert max(offs_f) < 1e-9, "反转后不该有正值"
print(f"  单边 + 反转：只用负侧 {min(offs_f):.3f}..{max(offs_f):.3f}")

# 峰宽：越大，接近满幅的区间越多（褶顶更宽）
def platform(pw):
    q = wave_math.WaveParams()
    q.count = 4
    q.amplitude = 1.0
    q.peak_width = pw
    q.smooth = 0.0
    vals = wave_math.offsets(2000, q, closed=True)
    return sum(1 for v in vals if v > 0.9) / len(vals)

plats = [platform(pw) for pw in (0.5, 0.65, 0.8)]
assert plats[0] < plats[1] < plats[2], f"峰宽变大时褶顶应更宽：{plats}"
print(f"  峰宽 0.5/0.65/0.8：褶顶占比 {plats[0]:.2f}/{plats[1]:.2f}/{plats[2]:.2f} ✓")

# 环形：首尾相接（j/n 采样），开链：两端落在 u=0 与 u=1（j/(n-1)）
q = wave_math.WaveParams()
q.count = 3
q.amplitude = 1.0
q.peak_width = 0.5
q.smooth = 0.0
closed_offs = wave_math.offsets(12, q, closed=True)
# count=3 时 12 个点每周期 4 点，首尾应能接上（第 0 个与第 12 个概念上相同）
assert len(closed_offs) == 12
open_offs = wave_math.offsets(12, q, closed=False)
assert abs(open_offs[0]) < 1e-9 and abs(open_offs[-1]) < 1e-9, \
    f"开链两端应落在波形的起点/终点：{open_offs[0]:.3f}..{open_offs[-1]:.3f}"
print("  环形按 j/n、开链按 j/(n-1) 采样，两端对齐 ✓")

# 每周期点数的提示
info = wave_math.wave_info(q, 12, closed=True)
assert info['count'] == 3 and abs(info['per_cycle'] - 4.0) < 1e-9
assert info['notes'], "每周期 4 点应给出提示"
info2 = wave_math.wave_info(q, 60, closed=True)
assert not info2['notes'], "每周期 20 点不该有提示"
print("  每周期点数提示：4 点有提醒、20 点无提醒 ✓")

print("== 生成器：直线边 ==")
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

o = make_strip()
select_lower(o)
n_sel = sum(1 for e in bmesh.from_edit_mesh(o.data).edges if e.select)
assert n_sel == 35, f"应选中 35 条下排边，实际 {n_sel}"
upper_before = upper_zs(o)

assert bpy.ops.meshgen.wave_edges(amplitude=0.2, count=12, peak_width=0.5,
                                  smooth=0.0) == {'FINISHED'}
s = o.meshgen_wave
assert s.is_generated and s.rebuild_error == "", s.rebuild_error
data = json.loads(s.wave_data)
assert len(data["coords"]) == 36, f"应记录 36 个点，实际 {len(data['coords'])}"
assert data["closed"] is False, "直边应记为开链"
print(f"  生成 OK：记录 {len(data['coords'])} 个点、开链")

ys = lower_ys(o)
spread = max(ys) - min(ys)
assert abs(spread - 0.4) < 0.02, f"对称模式起伏应约 0.4（±0.2），实际 {spread:.4f}"
print(f"  对称：y 起伏 {spread:.4f}（= 2×振幅）✓")

# 上排（缝线）必须一动不动
assert upper_zs(o) == upper_before, "上排顶点被动了！应只推选中的那排"
print("  上排缝线一个点都没动 ✓")

# 实时调参：单边
s.one_side = True
assert s.rebuild_error == "", s.rebuild_error
ys = lower_ys(o)
assert min(ys) > -0.01, f"单边模式不该有负值：{min(ys):.4f}"
assert abs((max(ys) - min(ys)) - 0.2) < 0.02, \
    f"单边起伏应约 0.2（0..振幅），实际 {max(ys) - min(ys):.4f}"
print(f"  切单边：y {min(ys):+.4f}..{max(ys):+.4f}（只朝一侧）✓")

# 振幅：幂等 + 线性
s.amplitude = 0.4
ys2 = lower_ys(o)
assert abs((max(ys2) - min(ys2)) - 0.4) < 0.02, f"振幅 0.4 时起伏应 0.4：{max(ys2)-min(ys2):.4f}"
s.amplitude = 0.2
ys3 = lower_ys(o)
assert abs((max(ys3) - min(ys3)) - 0.2) < 0.02, \
    f"改回 0.2 时起伏应回到 0.2（不能累加）：{max(ys3)-min(ys3):.4f}"
print("  振幅线性、反复调整不累加（幂等）✓")

# 周期数
s.count = 6
ys4 = lower_ys(o)
peaks = sum(1 for i in range(len(ys4))
            if ys4[i] > ys4[i - 1] and ys4[i] > ys4[(i + 1) % len(ys4)])
assert peaks >= 5, f"周期数 6 时应能看到约 6 个峰，实际 {peaks}"
print(f"  周期数 6：数出 {peaks} 个峰 ✓")

# 固定：清掉记录，形状保留
ys_before_fix = lower_ys(o)
assert bpy.ops.meshgen.wave_fix() == {'FINISHED'}
assert not s.is_generated and s.wave_data == ""
assert lower_ys(o) == ys_before_fix, "固定后形状不该变"
print("  固定：记录清空、形状保留 ✓")

print("== 生成器：环形边 ==")
# 圆柱下缘：一圈闭合边
me = bpy.data.meshes.new("cyl")
bm = bmesh.new()
bot, top = [], []
n = 24
for i in range(n):
    th = 2 * math.pi * i / n
    bot.append(bm.verts.new((math.cos(th), math.sin(th), 0.0)))
    top.append(bm.verts.new((math.cos(th), math.sin(th), 1.0)))
for i in range(n):
    j = (i + 1) % n
    bm.faces.new((bot[i], bot[j], top[j], top[i]))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
bm.normal_update()
bm.to_mesh(me)
bm.free()
me.update()
cyl = bpy.data.objects.new("cyl", me)
bpy.context.scene.collection.objects.link(cyl)
bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.objects.active = cyl
bpy.ops.object.mode_set(mode='EDIT')
bm = bmesh.from_edit_mesh(cyl.data)
bm.edges.ensure_lookup_table()
for e in bm.edges:
    e.select = (e.verts[0].co.z < 0.5 and e.verts[1].co.z < 0.5)
bmesh.update_edit_mesh(cyl.data)

assert bpy.ops.meshgen.wave_edges(amplitude=0.15, count=8, peak_width=0.5,
                                  smooth=0.0) == {'FINISHED'}
s2 = cyl.meshgen_wave
assert s2.rebuild_error == "", s2.rebuild_error
assert json.loads(s2.wave_data)["closed"] is True, "环形边应记为闭合"

# 环形：半径应出现起伏（里外推），且首尾相接（相邻两点距离不应有突跳）
bm = bmesh.from_edit_mesh(cyl.data)
bm.verts.ensure_lookup_table()
lower = [v for v in bm.verts if v.co.z < 0.5]
lower.sort(key=lambda v: math.atan2(v.co.y, v.co.x) % (2 * math.pi))
rs = [math.hypot(v.co.x, v.co.y) for v in lower]
spread = max(rs) - min(rs)
assert spread > 0.2, f"环形边的半径起伏应约 0.3（±0.15），实际 {spread:.4f}"
# 首尾相位连续：最后一点到第一点的半径差不应远大于相邻点的正常变化
diffs = [abs(rs[i + 1] - rs[i]) for i in range(len(rs) - 1)]
wrap = abs(rs[0] - rs[-1])
assert wrap < max(diffs) * 2.0, \
    f"首尾接缝处跳变过大：{wrap:.4f}（相邻最大 {max(diffs):.4f}）"
print(f"  环形：半径起伏 {spread:.3f}，首尾接缝连续（跳变 {wrap:.4f}）✓")

# 环形改周期数，首尾仍然连续
s2.count = 12
assert s2.rebuild_error == "", s2.rebuild_error
bm = bmesh.from_edit_mesh(cyl.data)
bm.verts.ensure_lookup_table()
lower = [v for v in bm.verts if v.co.z < 0.5]
lower.sort(key=lambda v: math.atan2(v.co.y, v.co.x) % (2 * math.pi))
rs = [math.hypot(v.co.x, v.co.y) for v in lower]
diffs = [abs(rs[i + 1] - rs[i]) for i in range(len(rs) - 1)]
wrap = abs(rs[0] - rs[-1])
assert wrap < max(diffs) * 2.0, f"周期改 12 后接缝跳变：{wrap:.4f}"
print("  环形改周期数 8→12：接缝仍然连续 ✓")

print("== 失效防护 ==")
# 顶点数变了（用户加了几何）→ 拒绝重推
bm = bmesh.from_edit_mesh(cyl.data)
bm.verts.ensure_lookup_table()
extra = bm.verts.new((5.0, 5.0, 5.0))
bmesh.update_edit_mesh(cyl.data)
s2.amplitude = 0.3
assert s2.rebuild_error, "顶点数变化后应拒绝重推并给出原因"
print(f"  加顶点后调参被拒：{s2.rebuild_error[:20]}… ✓")

print("== 恢复原始 ==")
bpy.ops.object.mode_set(mode='OBJECT')
bpy.data.objects.remove(cyl, do_unlink=True)
o = make_strip()
select_lower(o)
assert bpy.ops.meshgen.wave_edges(amplitude=0.25, count=10) == {'FINISHED'}
snap = [tuple(v.co) for v in o.data.vertices] if o.mode == 'OBJECT' else None
bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.objects.active = o
assert bpy.ops.meshgen.wave_clear() == {'FINISHED'}
assert not o.meshgen_wave.is_generated
# 恢复后下排应回到直线（y 全为 0）
ys = [v.co.y for v in o.data.vertices if abs(v.co.z) < 1e-6]
assert max(abs(y) for y in ys) < 1e-6, f"恢复后应回直线，实际最大偏离 {max(abs(y) for y in ys):.4f}"
print("  恢复原始：下排回到直线 ✓")
bpy.data.objects.remove(o, do_unlink=True)

print("== 注销 / 重注册 ==")
mesh_generator.unregister()
mesh_generator.register()
assert hasattr(bpy.types.Object, "meshgen_wave")
print("  注销后重注册：参数组仍在 ✓")

print("WAVE_SMOKE_OK")
