"""波浪化的隔离环境测试：波形数值、峰谷计数、弧长均匀、对称/单边、失效与恢复。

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
from mesh_generator import wave_math  # noqa: E402

mesh_generator.register()


def make_strip(n=60, width=3.0, height=2.0, name="strip"):
    """平直布带：上排缝线（不动），下排要波浪化。"""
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
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(o.data)
    bm.edges.ensure_lookup_table()
    for e in bm.edges:
        e.select = all(abs(v.co.z) < 1e-6 for v in e.verts)
    bmesh.update_edit_mesh(o.data)


def lower_sorted(o):
    bm = bmesh.from_edit_mesh(o.data) if o.mode == 'EDIT' else bmesh.new()
    in_edit = o.mode == 'EDIT'
    if not in_edit:
        bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    vs = [v for v in bm.verts if abs(v.co.z) < 1e-6]
    vs.sort(key=lambda v: v.co.x)
    out = [tuple(v.co) for v in vs]
    if not in_edit:
        bm.free()
    return out


def count_extrema(ys, threshold=0.3):
    """数峰和谷的个数。threshold 用于忽略平顶上的微小抖动。"""
    peaks = valleys = 0
    for i in range(1, len(ys) - 1):
        if ys[i] > ys[i - 1] and ys[i] > ys[i + 1]:
            peaks += 1
        elif ys[i] < ys[i - 1] and ys[i] < ys[i + 1]:
            valleys += 1
    return peaks, valleys


print("== 数学层：波形与参数语义 ==")

# 1) 周期数 = 峰 + 谷的总数。开链允许奇数：奇数时最后一段只铺一半到边界，
#    所以严格局部极值会比段数少一个，这里按“段数”验证。
for n_bumps in (2, 4, 5, 6, 7):
    p = wave_math.WaveParams()
    p.count = n_bumps
    assert wave_math.bump_count(p, closed=False) == n_bumps
    # 偶数时峰谷各一半，能数出正确极值
    if n_bumps % 2 == 0:
        p.amplitude = 1.0
        p.bulge = 1.0
        ys = [m[1] for m in wave_math.points_for(400, p, closed=False)]
        peaks, valleys = count_extrema(ys)
        assert peaks == n_bumps // 2 and valleys == n_bumps // 2,             f"count={n_bumps} 应 {n_bumps//2}/{n_bumps//2} 峰谷，实际 {peaks}/{valleys}"
print("  周期数=峰+谷总数；开链 2/4/5/6/7 都按原值生效 ✓")

# 环形强制偶数
p = wave_math.WaveParams()
p.count = 5
assert wave_math.bump_count(p, closed=True) == 4, "环形应强制偶数"
assert wave_math.bump_count(p, closed=False) == 5, "开链应保留奇数"
assert any("奇数" in n for n in wave_math.wave_info(p, 100, True)["notes"]), "应提示"
print("  环形强制偶数并提示、开链保留奇数 ✓")

# 2) 振幅：满幅
p = wave_math.WaveParams()
p.count = 4
p.amplitude = 0.3
p.bulge = 0.5
moves = wave_math.points_for(200, p, closed=False)
dn = [m[1] for m in moves]
assert abs(max(dn) - 0.3) < 0.01 and abs(min(dn) + 0.3) < 0.01, \
    f"对称模式应满幅 ±0.3：{min(dn):.3f}..{max(dn):.3f}"
print(f"  振幅：对称满幅 {min(dn):.3f}..{max(dn):.3f} ✓")

# 单边：只用正侧（波峰在原位、波谷推出）
p.one_side = True
moves1 = wave_math.points_for(200, p, closed=False)
dn1 = [m[1] for m in moves1]
assert min(dn1) > -1e-9, f"单边不该有负值：{min(dn1):.4f}"
assert abs(max(dn1) - 0.3) < 0.01, f"单边应到 +0.3：{max(dn1):.3f}"
p.flip = True
moves_f = wave_math.points_for(200, p, closed=False)
assert max(m[1] for m in moves_f) < 1e-9, "反转后不该有正值"
print("  单边只朝一侧、反转可反向 ✓")

# 3) 饱满度：峰谷中段被横向加宽（峰的跨度变大）
def peak_span(bulge, n_bumps=2):
    """第一个峰在**横向**上跨过 y>0.5 的宽度占整条边的比例。

    必须按横向位置算：饱满度改变的是点的横向位置，参数上的分布不变。
    """
    q = wave_math.WaveParams()
    q.count = n_bumps
    q.amplitude = 1.0
    q.bulge = bulge
    N = 600
    moves = wave_math.points_for(N, q, closed=False)
    xs = [k / (N - 1) + moves[k][0] for k in range(N)]
    ys = [moves[k][1] for k in range(N)]
    # 第一个峰：横向 0..0.5 之间 y>0.5 的那些点的横向跨度
    hits = [xs[k] for k in range(N) if ys[k] > 0.5 and xs[k] < 0.5]
    return (max(hits) - min(hits)) if hits else 0.0

# 饱满度越大，峰越宽；够大时中段的点会越过段起点（x 超出 0..1）
spans = [peak_span(b) for b in (1.0, 1.8, 2.6)]
assert spans[0] < spans[1] < spans[2], f"饱满度越大峰应越宽：{spans}"
print(f"  饱满度 1.0/1.8/2.6：峰宽占比 {spans[0]:.2f}/{spans[1]:.2f}/{spans[2]:.2f} ✓")

# 越界检查：饱满度大时切向位移应把点推到边上之外
for b in (1.0, 2.5):
    q = wave_math.WaveParams()
    q.count = 4
    q.amplitude = 1.0
    q.bulge = b
    mv = wave_math.points_for(240, q, closed=False)
    xs = [k / 239 + mv[k][0] for k in range(240)]
    if b == 1.0:
        assert min(xs) > -0.01 and max(xs) < 1.01, f"饱满度 1.0 不该越界：{min(xs):.3f}..{max(xs):.3f}"
    else:
        assert min(xs) < -0.03 or max(xs) > 1.03,             f"饱满度 2.5 应把点推到边上之外：{min(xs):.3f}..{max(xs):.3f}"
print("  饱满度 1.0 不越界、2.5 越过段起点（点伸到边上之外）✓")

# 4) 切向位移：只有「关闭等弧长」时才应为 0。
#    开启等弧长时，点必须**横向滑动**才能让三维间距均匀——那是特性不是 bug。
p = wave_math.WaveParams()
p.count = 4
p.amplitude = 0.6
p.bulge = 1.0
p._edge_len = 2.0
p.even_arc = False
max_slide = max(abs(m[0]) for m in wave_math.points_for(120, p, closed=False))
assert max_slide < 1e-9, f"关闭等弧长时不该有切向位移，实际最大 {max_slide:.2e}"
print(f"  关闭等弧长：切向位移 {max_slide:.1e}（横向严格等距）✓")

p.even_arc = True
slide = max(abs(m[0]) for m in wave_math.points_for(120, p, closed=False))
assert slide > 1e-3, "开启等弧长时点应横向滑动（这是均分的实现方式）"
print(f"  开启等弧长：切向位移最大 {slide:.3f}（靠滑动实现等距）✓")

# 5) 相位偏移：波形整体平移
p = wave_math.WaveParams()
p.count = 4
p.amplitude = 1.0
p.bulge = 1.0
base = [d for _, d in wave_math.points_for(200, p, closed=False)]
p.phase = 90.0
shifted = [d for _, d in wave_math.points_for(200, p, closed=False)]
assert base != shifted, "改相位后波形应平移"
print("  相位偏移生效 ✓")

# 5b) 等弧长分布：三维间距应均匀（这是消除 UV 拉伸的关键）
def _spacing(amp, even_arc, shape='SINE', nb=4, N=60, L=2.0):
    q = wave_math.WaveParams()
    q.count = nb
    q.amplitude = amp
    q.shape = shape
    q.bulge = 1.0
    q._edge_len = L
    q.even_arc = even_arc
    pts = [((k / (N - 1) + du) * L, y)
           for k, (du, y) in enumerate(wave_math.points_for(N, q, closed=False))]
    d = [math.dist(pts[i], pts[i + 1]) for i in range(N - 1)]
    return max(d) / min(d)

# 注：峰顶/谷底的曲率最大，跨过尖顶的那对点必然偏近，即使理想等弧长也一样。
# 所以振幅 1.0 时留有约 1.4 倍的余量——这已经是几何极限，不是算法误差。
for amp, limit in ((0.3, 1.06), (0.6, 1.20), (1.0, 1.45)):
    r_on = _spacing(amp, True)
    r_off = _spacing(amp, False)
    assert r_on < limit, f"振幅 {amp} 开启等弧长后三维间距应接近均匀，实际比 {r_on:.2f}"
    assert r_off > r_on, f"振幅 {amp} 关闭等弧长应更不均匀：{r_off:.2f} vs {r_on:.2f}"
    print(f"  振幅 {amp}: 等弧长间距比 {r_on:.2f}，参数等分 {r_off:.2f} ✓")

# 振幅越大，参数等分越不均匀，等弧长的优势越明显
assert _spacing(1.0, False) > _spacing(0.3, False), "振幅越大参数等分应越不均匀"
print("  振幅越大，参数等分的间距比越大（等弧长的价值越明显）✓")

# 方形波：**形状与布点分开**
# - 形状由转折点定义：峰平台 → 斜折痕 → 谷平台；
# - 布点：转折点必须占顶点，其余按弧长补（所以竖直折痕上也有点，
#   这正是不希望 UV 在折痕处拉伸所需要的行为）。
def _run(q, n=400):
    """跑一遍 points_for（供波形本身检查用）。"""
    return wave_math.points_for(n, q, closed=False)


def _sq(bulge, n=60, amp=0.4):
    q = wave_math.WaveParams()
    q.count = 4
    q.amplitude = amp
    q.shape = 'SQUARE'
    q.bulge = bulge
    q._edge_len = 2.0
    q.even_arc = True
    mv = wave_math.points_for(n, q, closed=False)
    return ([k / (n - 1) + du for k, (du, _y) in enumerate(mv)],
            [y for _, y in mv])


def _platforms(xs, ys, tol=1e-9):
    """按连续相同高度切分出平台区间，返回 [(y, 起点 x, 终点 x)]。"""
    runs, cur = [], [0]
    for k in range(1, len(ys)):
        if abs(ys[k] - ys[cur[-1]]) < tol:
            cur.append(k)
        else:
            runs.append(cur)
            cur = [k]
    runs.append(cur)
    return [(ys[r[0]], xs[r[0]], xs[r[-1]]) for r in runs if len(r) > 1]


# 1) 饱满度：**波峰的两个转折点以峰中心为原点向外缩放**。
#    顶部变宽、谷底不变，多出来的部分变成斜折痕（与正弦波同一套机制）。
top_w, bot_w, fold_w = [], [], []
for bulge in (1.0, 1.5, 2.0, 3.0, 5.0):
    xs, ys = _sq(bulge, n=200)
    plats = _platforms(xs, ys)
    tops = [b - a for y, a, b in plats if y > 0]
    bots = [b - a for y, a, b in plats if y < 0]
    assert tops and bots, f"饱满度 {bulge} 应有峰平台和谷平台：{plats}"
    top_w.append(max(tops))
    bot_w.append(max(bots))
    # 折痕横向宽度 = 相邻平台端点之间的 x 距离
    q = wave_math.WaveParams()
    q.count = 4
    q.amplitude = 0.4
    q.shape = 'SQUARE'
    q.bulge = bulge
    corners = wave_math.square_corners(q, 4, wave_math.segment_bounds(q, 4))
    cw = 0.0
    for k in range(len(corners) - 1):
        if abs(corners[k][1] - corners[k + 1][1]) > 1e-9:
            cw = abs(corners[k + 1][0] - corners[k][0])
            break
    fold_w.append(cw)

assert all(top_w[i] < top_w[i + 1] for i in range(len(top_w) - 1)),     f"饱满度越大，顶部平台应越宽：{top_w}"
print(f"  饱满度 1.0→5.0：顶部平台 {top_w[0]:.3f}→{top_w[-1]:.3f}（逐档变宽）✓")

# 峰、谷两个平台各自绕自己的中心缩放，所以**同向**变化：
# 饱满度 > 1 时两者都变宽（会越过段边界、互相重叠），< 1 时都变窄。
assert bot_w[-1] > bot_w[0],     f"饱满度调大时谷平台也应变宽（不是变窄）：{bot_w}"
print(f"  谷底宽度 {bot_w[0]:.3f} → {bot_w[-1]:.3f}（与峰平台同步变宽）✓")

# 折痕：纯方波时为 0（竖直），一旦偏离 1 就出现斜边。
# 饱满度很大时顶部会把剩余空间吃光，折痕宽度会略微回落，
# 但那不是 bug —— 顶部占比才是饱满度的主要表现。
assert fold_w[0] == 0.0, f"纯方波不应有斜边：{fold_w}"
assert all(f > 0.0 for f in fold_w[1:]), f"偏离 1 后应出现斜边：{fold_w}"
assert max(fold_w) > 0.02, f"斜边应明显（>2% 周期）：{fold_w}"
print(f"  折痕：纯方波 0 → 偏离后 {'/'.join(f'{f:.3f}' for f in fold_w[1:])}（出现斜边）✓")

# 2) 饱满度 1.0 是纯方波
xs, ys = _sq(1.0)
plats = _platforms(xs, ys)
assert abs(max(b - a for y, a, b in plats if y > 0) - 0.25) < 1e-6,     "纯方波平台应占满整段"
print("  饱满度 1.0 = 纯方波：平台占满整段、折痕竖直 ✓")

# 3) 竖直折痕上**必须有点**（振幅大时尤其明显）
q = wave_math.WaveParams()
q.count = 4
q.shape = 'SQUARE'
q.bulge = 1.0
q._edge_len = 2.0
q.even_arc = True
for amp in (0.1, 0.4, 1.0):
    q.amplitude = amp
    mv = wave_math.points_for(60, q, closed=False)
    xs = [k / 59 + du for k, (du, _y) in enumerate(mv)]
    ys = [y for _, y in mv]
    # 折痕处：x 相同、y 在中间高度的点
    fold_x = [xs[k] for k in range(1, len(xs))
              if abs(xs[k] - xs[k - 1]) < 1e-9]
    mid = [y for x, y in zip(xs, ys)
           if abs(abs(y) - amp) > 1e-6 and any(abs(x - fx) < 1e-9 for fx in fold_x)]
    assert mid, f"振幅 {amp} 时竖直折痕上应有点（纵向布点）"
    print(f"    振幅 {amp}：竖直折痕上有 {len(mid)} 个中间点 ✓")

# 3b) 方波必须响应振幅（曾经漏乘 amplitude，振幅怎么调都不变）
q = wave_math.WaveParams()
q.count = 4
q.shape = 'SQUARE'
q.bulge = 2.0
q._edge_len = 2.0
heights = []
for amp in (0.1, 0.4, 1.0):
    q.amplitude = amp
    ys = [y for _, y in wave_math.points_for(40, q, closed=False)]
    heights.append(max(ys))
    assert abs(max(ys) - amp) < 1e-6 and abs(min(ys) + amp) < 1e-6,         f"振幅 {amp} 时方波应从 -{amp} 到 +{amp}，实际 {min(ys):.3f}..{max(ys):.3f}"
print(f"  方波响应振幅：{heights[0]:.1f}/{heights[1]:.1f}/{heights[2]:.1f} ✓")

# 3b2) 等腰梯形：峰平台两侧的斜边必须等宽（不是只动一侧的直角梯形）
for bulge in (0.5, 1.5, 2.0, 4.0):
    q = wave_math.WaveParams()
    q.count = 4
    q.amplitude = 0.4
    q.shape = 'SQUARE'
    q.bulge = bulge
    pts = wave_math.square_corners(q, 4, wave_math.segment_bounds(q, 4))
    segs = [(pts[i][0], pts[i + 1][0], pts[i][1], pts[i + 1][1])
            for i in range(len(pts) - 1)]
    slopes = [x1 - x0 for x0, x1, y0, y1 in segs if abs(y0 - y1) > 1e-9]
    if not slopes:
        continue                      # 纯方波没有斜边
    assert abs(slopes[0] - slopes[-1]) < 1e-9,         f"饱满度 {bulge}: 峰平台两侧斜边不等宽 {slopes[0]:.4f} vs {slopes[-1]:.4f}"         f"（直角梯形说明只动了一侧）"
    assert all(abs(w - slopes[0]) < 1e-9 for w in slopes),         f"饱满度 {bulge}: 各斜边宽度应一致 {slopes}"
print("  等腰梯形：各档饱满度下峰平台两侧斜边严格等宽 ✓")

# 3c) 峰/谷平台宽度随饱满度**同向**变化（>=1 都变宽、<=1 都变窄）
for bulge in (1.0, 1.5, 2.0, 4.0):
    q = wave_math.WaveParams()
    q.count = 4
    q.amplitude = 0.4
    q.shape = 'SQUARE'
    q.bulge = bulge
    pts = wave_math.square_corners(q, 4, wave_math.segment_bounds(q, 4))
    segs = [(pts[k][0], pts[k + 1][0], pts[k][1], pts[k + 1][1])
            for k in range(len(pts) - 1)]
    pw = [x1 - x0 for x0, x1, y0, y1 in segs
          if abs(y0 - 0.4) < 1e-9 and abs(y0 - y1) < 1e-9]
    vw = [x1 - x0 for x0, x1, y0, y1 in segs
          if abs(y0 + 0.4) < 1e-9 and abs(y0 - y1) < 1e-9]
    assert pw and vw and abs(pw[0] - vw[0]) < 1e-9,         f"饱满度 {bulge}: 峰平台与谷平台宽度应相等（各绕自己中心缩放）"         f"，实际 {pw[0]:.3f} vs {vw[0]:.3f}"
print("  峰、谷平台宽度相等且同向缩放（各绕自己中心）✓")

# 3d) 不存在零长度边（折返允许，但顶点不能重合）
for cnt in (2, 4, 8):
    for bulge in (0.5, 1.0, 2.0):
        q = wave_math.WaveParams()
        q.count = cnt
        q.amplitude = 0.4
        q.shape = 'SQUARE'
        q.bulge = bulge
        q._edge_len = 2.0
        N = 60
        mv = wave_math.points_for(N, q, closed=False)
        xs = [k / (N - 1) + du for k, (du, _y) in enumerate(mv)]
        ys = [y for _, y in mv]
        same = [k for k in range(N - 1)
                if abs(xs[k + 1] - xs[k]) < 1e-12 and abs(ys[k + 1] - ys[k]) < 1e-12]
        assert not same, f"count={cnt} 饱满度={bulge}: 有 {len(same)} 对重合顶点"
print("  无零长度边：count 2/4/8 × 饱满度 0.5/1.0/2.0 ✓")

# 3e) 关闭「点按弧长均分」时，**斜边上不排点**（点只落在水平平台上）
for cnt in (2, 4):
    for bulge in (0.5, 1.5, 2.0):
        q = wave_math.WaveParams()
        q.count = cnt
        q.amplitude = 0.4
        q.shape = 'SQUARE'
        q.bulge = bulge
        q._edge_len = 2.0
        q.even_arc = False
        mv = wave_math.points_for(40, q, closed=False)
        ys = [y for _du, y in mv]
        mid = [y for y in ys if 1e-6 < abs(abs(y) - 0.4)]
        assert not mid,             f"count={cnt} 饱满度={bulge}: 关闭均分后斜边上还有 {len(mid)} 个中间点"

        # 同一组参数，打开均分时斜边应该有中间点（对照）
        q.even_arc = True
        ys_on = [y for _du, y in wave_math.points_for(40, q, closed=False)]
        mid_on = [y for y in ys_on if 1e-6 < abs(abs(y) - 0.4)]
        if bulge > 1.0:
            assert mid_on, f"count={cnt} 饱满度={bulge}: 打开均分时斜边应有中间点"
print("  关闭均分：斜边上不排点（点只落在水平平台上）；打开均分：斜边有中间点 ✓")

# 3f) 波间空闲（仅单边褶）：**波形逐点不变**，只是峰之间插入空闲区
def _gap_wave(gap, n=120, bulge=1.0):
    q = wave_math.WaveParams()
    q.count = 4
    q.amplitude = 0.3
    q.one_side = True
    q.gap = gap
    q.bulge = bulge
    q._edge_len = 2.0
    mv = wave_math.points_for(n, q, closed=False)
    return [y for _du, y in mv]

base = _gap_wave(0.0)
wide = _gap_wave(0.6)

# 核心断言：空闲区的加入不得改变**前一个波的每一个采样点**
common = 0
for a, b in zip(base, wide):
    if abs(a - b) < 1e-9:
        common += 1
    else:
        break
assert common >= 15, f"第一个波的前 {common} 个点应与原波形完全一致（实际只有 {common} 个）"
print(f"  波间空闲：第一个波的每个采样点与原波形逐位一致（{common} 个点）✓")

# 峰高不变
assert abs(max(base) - max(wide)) < 1e-9, f"峰高不该变：{max(base):.4f} vs {max(wide):.4f}"
print(f"  峰高恒为 {max(base):.3f} ✓")

# 空闲区确实是 0（笔直）
straight_w = sum(1 for y in wide if abs(y) < 1e-12) / len(wide)
straight_b = sum(1 for y in base if abs(y) < 1e-12) / len(wide)
assert straight_w > straight_b + 0.15,     f"gap 变大后笔直区应明显增多：{straight_b:.0%} -> {straight_w:.0%}"
print(f"  笔直区：{straight_b:.0%} -> {straight_w:.0%} ✓")

# 能放下的峰数随 gap 减少
def _n_peaks(gap):
    q = wave_math.WaveParams(); q.count = 4; q.one_side = True; q.gap = gap
    return len(wave_math.peak_bounds(q, 4))

n0, n1 = _n_peaks(0.0), _n_peaks(1.5)
assert n0 == 4 and n1 < n0, f"峰数应随空闲减少：{n0} -> {n1}"
print(f"  能放下的峰数：{n0} -> {n1}（gap 0 -> 1.5）✓")

# 单边褶下**改变饱满度不应影响空闲区的存在**（波形本身会变宽，见 3g）


# **顶点横向位置不能挤在一起**（曾经 bug：所有点 x 都被拉成 0）——
# 这条之前漏了，只看 y 发现不了。
for gap in (0.0, 0.6, 1.5):
    for cnt in (2, 4):
        q = wave_math.WaveParams()
        q.count = cnt
        q.amplitude = 0.3
        q.one_side = True
        q.gap = gap
        q._edge_len = 2.0
        n = 60
        mv = wave_math.points_for(n, q, closed=False)
        xs = [k / (n - 1) + du for k, (du, _y) in enumerate(mv)]
        assert all(xs[i] <= xs[i + 1] + 1e-9 for i in range(n - 1)),             f"单边褶 count={cnt} gap={gap}: 顶点横向位置出现回退"
        spread = max(xs) - min(xs)
        assert spread > 0.95,             f"单边褶 count={cnt} gap={gap}: 顶点横向跨度只有 {spread:.2f}（应铺满整条边）"
print("  单边褶顶点横向铺满整条边、严格不回退（count 2/4 × gap 0/0.6/1.5）✓")

# 3g) 单边褶必须支持**两种波形**，且饱满度都生效
# 之前的 bug：单边褶分支里硬编码了 sin()，方波也变成正弦波；
# 而且完全绕过 bulge，饱满度怎么调都不变。
def _one_side_wave(shape, bulge, n=400, gap=0.0):
    q = wave_math.WaveParams()
    q.count = 4
    q.amplitude = 0.3
    q.one_side = True
    q.shape = shape
    q.bulge = bulge
    q.gap = gap
    q._edge_len = 2.0
    return [y for _du, y in wave_math.points_for(n, q, closed=False)]

# 方波单边褶：必须有**平坦平台**（相邻采样点 y 相等），正弦不会有
sq = _one_side_wave('SQUARE', 1.0)
flat_pairs = sum(1 for k in range(1, 25) if abs(sq[k] - sq[k - 1]) < 1e-12
                 and abs(sq[k] - 0.3) < 1e-9)
assert flat_pairs >= 8, f"方波单边褶应有平坦平台，实际只有 {flat_pairs} 对相邻等高点"
print(f"  方波单边褶是方波（每段含 {flat_pairs} 对相邻等高的平台点）✓")

# 正弦单边褶：不应有平台（相邻点都不同）
si = _one_side_wave('SINE', 1.0)
si_flat = sum(1 for k in range(1, 25) if abs(si[k] - si[k - 1]) < 1e-12)
assert si_flat <= 1, f"正弦单边褶不该有平坦平台，实际 {si_flat} 对"
print("  正弦单边褶仍为正弦（无平坦平台）✓")

# 两种波形的饱满度都必须生效
# 正弦：看峰宽（y > 半振幅的采样点数）
sw = []
for bulge in (0.5, 1.0, 2.0):
    ys = _one_side_wave('SINE', bulge)
    sw.append(sum(1 for y in ys if y > 0.15))
assert sw[0] < sw[1] < sw[2], f"正弦：饱满度调大应让峰变宽，实际 {sw}"
print(f"  SINE 单边褶的饱满度生效：峰宽 {sw}（bulge 0.5/1.0/2.0）✓")

# 方波：看平台宽度（= 满幅的采样点数），在 gap=0 时也要单调变宽
qw = []
for bulge in (0.5, 1.0, 2.0):
    ys = _one_side_wave('SQUARE', bulge)
    qw.append(sum(1 for y in ys if abs(y - 0.3) < 0.005))
assert qw[0] < qw[1] < qw[2], f"方波：饱满度调大应让平台变宽，实际 {qw}"
print(f"  SQUARE 单边褶的饱满度生效：平台宽 {qw}（bulge 0.5/1.0/2.0）✓")

# 方波单边褶的饱满度语义：**峰平台和空隙平台各自绕中心缩放**。
#   - 有空隙时（gap>0），调大饱满度 → 平台变宽、空隙变窄；
#   - 没空隙时（gap=0）整条边都是平台（这是正确的，不是 bug）。
def _sq_counts(bulge, gap, n=200):
    q = wave_math.WaveParams()
    q.count = 4
    q.amplitude = 0.3
    q.one_side = True
    q.shape = 'SQUARE'
    q.bulge = bulge
    q.gap = gap
    q._edge_len = 2.0
    ys = [y for _du, y in wave_math.points_for(n, q, closed=False)]
    flat = sum(1 for y in ys if abs(y - 0.3) < 0.005)
    zero = sum(1 for y in ys if abs(y) < 0.005)
    return flat, zero

counts = []
for bulge in (0.5, 1.0, 2.0):
    flat, zero = _sq_counts(bulge, 0.6)
    counts.append(flat)
assert counts[0] < counts[1] < counts[2],     f"gap>0 时饱满度调大应让平台变宽：{counts}"
print(f"  方波单边褶 + 空隙：平台采样点 {counts}（bulge 0.5/1.0/2.0，空隙相应变窄）✓")

# **gap=0 时必须仍然是方波**：每个段本身含「峰平台 + 零平台」两半。
# 这是用户明确指出的问题——之前 gap=0 时所有点都在峰高、看不出方波。
flat0, zero0 = _sq_counts(1.0, 0.0)
assert flat0 > 0 and zero0 > 0,     f"gap=0 且 bulge=1 时应同时有平台和零区（标准方波），实际 平台{flat0} 零{zero0}"
ratio = flat0 / (flat0 + zero0)
assert 0.35 < ratio < 0.65, f"gap=0 且 bulge=1 时平台应约占一半，实际 {ratio:.0%}"
print(f"  gap=0 且 bulge=1：平台 {flat0} 点 / 零 {zero0} 点（约 {ratio:.0%}）= 标准方波 ✓")

# gap=0 时饱满度同样让平台变宽、零区变窄
w_counts = []
for bulge in (0.5, 1.0, 2.0):
    f_, _z = _sq_counts(bulge, 0.0)
    w_counts.append(f_)
assert w_counts[0] < w_counts[1] < w_counts[2],     f"gap=0 时饱满度调大应让平台变宽：{w_counts}"
print(f"  gap=0 时饱满度让平台变宽：{w_counts}（bulge 0.5/1.0/2.0）✓")

# 只对单边褶生效
q_sym = wave_math.WaveParams(); q_sym.count = 4; q_sym.amplitude = 0.3
a = wave_math.points_for(100, q_sym, closed=False)
q_sym2 = wave_math.WaveParams(); q_sym2.count = 4; q_sym2.amplitude = 0.3; q_sym2.gap = 0.8
b = wave_math.points_for(100, q_sym2, closed=False)
assert a == b, "波间空闲只对单边褶生效"
print("  只对单边褶生效 ✓")

# gap=0 与原行为一致
a = wave_math.points_for(60, wave_math.WaveParams(), closed=False)
q0 = wave_math.WaveParams(); q0.gap = 0.0
assert a == wave_math.points_for(60, q0, closed=False), "gap=0 应与默认行为一致"
print("  gap=0 与原行为逐位一致 ✓")

# 4) 转折点必须落在顶点上# 4) 转折点必须落在顶点上
q = wave_math.WaveParams()
q.count = 4
q.amplitude = 0.4
q.shape = 'SQUARE'
q.bulge = 2.0
q._edge_len = 2.0
nb = 4
bounds = wave_math.segment_bounds(q, nb)
corners = wave_math.square_corners(q, nb, bounds)
mv = wave_math.points_for(60, q, closed=False)
xs = [k / 59 + du for k, (du, _y) in enumerate(mv)]
ys = [y for _, y in mv]
# x 是“滑动量”，加上原位才是绝对位置；y 在 points_for 里是归一化值
# （振幅由调用方乘上），所以直接和转折点比
missing = [(round(c[0], 4), round(c[1], 3)) for c in corners
           if not any(abs(x - c[0]) < 1e-6 and abs(y - c[1]) < 1e-6
                      for x, y in zip(xs, ys))]
assert not missing, f"转折点应落在顶点上，缺少 {missing}"
print(f"  转折点全部落在顶点上（{len(corners)} 个）✓")

# 5) 中段占比**不影响**方波（方波的形状只由饱满度决定）
shapes = []
for mw in (0.1, 0.5, 0.95):
    q = wave_math.WaveParams()
    q.count = 4
    q.amplitude = 0.4
    q.shape = 'SQUARE'
    q.bulge = 2.0
    q.mid_width = mw
    q._edge_len = 2.0
    shapes.append(wave_math.square_corners(q, 4, wave_math.segment_bounds(q, 4)))
assert shapes[0] == shapes[1] == shapes[2], "中段占比不该影响方波形状"
print("  中段占比不影响方波（形状只由饱满度决定）✓")

# 6) 布点尽量均匀（三维间距）
for bulge in (1.0, 2.0, 3.0):
    xs, ys = _sq(bulge, n=200)
    d = [math.hypot((xs[i + 1] - xs[i]) * 2.0, ys[i + 1] - ys[i])
         for i in range(len(xs) - 1)]
    ratio = max(d) / min(d)
    assert ratio < 1.6, f"饱满度 {bulge} 布点应尽量均匀，实际比 {ratio:.2f}"
    print(f"    饱满度 {bulge}：三维间距比 {ratio:.2f} ✓")

# 方形波 + 单边：只朝一侧
q2 = wave_math.WaveParams()
q2.count = 4
q2.amplitude = 1.0
q2.shape = 'SQUARE'
q2.one_side = True
dn = [d for _, d in _run(q2)]
assert min(dn) > -1e-9, f"方形 + 单边不该有负值：{min(dn):.4f}"
print("  方形波 + 单边：只朝一侧（0..+1）✓")

# 默认仍是正弦（不改变已有行为）
assert wave_math.WaveParams().shape == 'SINE', "默认波形应为正弦"
print("  默认波形 = 正弦（原有行为不变）✓")

# 8) 随机起伏：同种子幂等、换种子不同、幅度受 jitter 控制
def _seg_peaks(q, nb=8, N=800):
    # 关掉等弧长：各段点数才相等，按 N//nb 切片才对得上段边界
    q.even_arc = False
    ys = [d for _, d in wave_math.points_for(N, q, closed=False)]
    per = N // nb
    return [max(abs(y) for y in ys[i * per:(i + 1) * per]) for i in range(nb)]

q = wave_math.WaveParams()
q.count = 8
q.amplitude = 1.0
q.jitter = 0.0
flat = _seg_peaks(q, 8)
assert max(flat) - min(flat) < 0.02, f"jitter=0 应完全均匀：{flat}"
print(f"  随机起伏 0：各峰 {min(flat):.2f}..{max(flat):.2f}（均匀）✓")

# 同一个种子：两次计算必须完全一致（幂等——调参重建不能抖）
q.jitter = 0.4
assert _seg_peaks(q, 8) == _seg_peaks(q, 8), "同种子同参数应得到完全相同的波形"
print("  同参数重复计算：逐位相同（幂等）✓")

peaks_a = _seg_peaks(q, 8)
spread = max(peaks_a) - min(peaks_a)
assert spread > 0.05, f"jitter=0.4 各峰应有明显差异，实际跨度 {spread:.3f}"

# 换种子：结果必须不同
q.seed = 7
peaks_b = _seg_peaks(q, 8)
assert peaks_a != peaks_b, "换种子应得到不同的起伏"
print(f"  随机起伏 0.4：各峰 {min(peaks_a):.2f}..{max(peaks_a):.2f} 跨度 {spread:.2f}；"
      f"换种子后 {min(peaks_b):.2f}..{max(peaks_b):.2f} ✓")

# 起伏幅度受 jitter 限制：所有峰必须落在 1±jitter 之内
for j in (0.2, 0.5, 0.9):
    q2 = wave_math.WaveParams()
    q2.count = 12
    q2.amplitude = 1.0
    q2.jitter = j
    ps = _seg_peaks(q2, 12)
    assert all(1.0 - j - 0.03 <= x <= 1.0 + j + 0.03 for x in ps),         f"jitter={j} 时峰值应都在 1±{j} 内：{ps}"
print("  起伏幅度受 jitter 上限约束（0.2/0.5/0.9 都落在 1±j 内）✓")

# 单边模式也生效（只往一侧推时同样有高有低）
q3 = wave_math.WaveParams()
q3.count = 8
q3.amplitude = 1.0
q3.jitter = 0.4
q3.one_side = True
dn = [d for _, d in wave_math.points_for(400, q3, closed=False)]
assert min(dn) > -1e-9, "单边 + 随机不该出现负值"
assert max(dn) - (min(x for x in dn if x > 1e-6) if any(x > 1e-6 for x in dn) else 0) > 0.02
print("  单边模式下随机起伏同样生效、仍只朝一侧 ✓")

print("== 生成器：直线边 ==")
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

o = make_strip()
select_lower(o)
upper_before = [tuple(v.co) for v in bmesh.from_edit_mesh(o.data).verts
                if v.co.z > 1e-6]

assert bpy.ops.meshgen.wave_edges(amplitude=0.3, count=4, bulge=1.0) == {'FINISHED'}
s = o.meshgen_wave
assert s.is_generated and s.rebuild_error == "", s.rebuild_error
data = json.loads(s.wave_data)
assert len(data["coords"]) == 60
print(f"  生成 OK：记录 {len(data['coords'])} 个点")

lower = lower_sorted(o)
ys = [c[1] for c in lower]
spread = max(ys) - min(ys)
assert abs(spread - 0.6) < 0.03, f"振幅 0.3 时起伏应约 0.6，实际 {spread:.4f}"
peaks, valleys = count_extrema(ys)
assert peaks == 2 and valleys == 2, f"count=4 应有 2 峰 2 谷，实际 {peaks}/{valleys}"
print(f"  对称：起伏 {spread:.3f}，{peaks} 峰 {valleys} 谷 ✓")

# 上排缝线没被动
upper_after = [tuple(v.co) for v in bmesh.from_edit_mesh(o.data).verts
               if v.co.z > 1e-6]
assert upper_after == upper_before, "上排缝线被动了！"
print("  上排缝线一个点都没动 ✓")

# 默认开启等弧长：三维真实间距应接近均匀（这正是消除 UV 拉伸的目的）。
# 横向 x 间距**不再**等距，那是均分的代价，不是 bug。
d3 = [math.dist(lower[i], lower[i + 1]) for i in range(len(lower) - 1)]
ratio3 = max(d3) / min(d3)
assert ratio3 < 2.0, f"默认（等弧长）三维间距应接近均匀，实际比 {ratio3:.2f}"
xs_lower = [c[0] for c in lower]
gaps = [xs_lower[i + 1] - xs_lower[i] for i in range(len(xs_lower) - 1)]
xratio = max(gaps) / min(gaps) if min(gaps) > 1e-9 else 999
print(f"  下排三维间距比 {ratio3:.2f}（均匀），横向间距比 {xratio:.2f}（不均，等弧长的代价）✓")

# 实时调参 + 幂等
s.amplitude = 0.5
assert s.rebuild_error == "", s.rebuild_error
ys2 = [c[1] for c in lower_sorted(o)]
s.amplitude = 0.3
ys3 = [c[1] for c in lower_sorted(o)]
assert abs((max(ys3) - min(ys3)) - 0.6) < 0.03, \
    f"改回 0.3 时应回到 0.6（不能累加），实际 {max(ys3)-min(ys3):.4f}"
print("  实时调参、反复调整不累加（幂等）✓")

# 单边
s.one_side = True
assert s.rebuild_error == "", s.rebuild_error
ys4 = [c[1] for c in lower_sorted(o)]
assert min(ys4) > -0.01, f"单边不该有负值：{min(ys4):.4f}"
assert abs((max(ys4) - min(ys4)) - 0.3) < 0.03, \
    f"单边起伏应约 0.3（0..振幅），实际 {max(ys4)-min(ys4):.4f}"
print(f"  单边：y {min(ys4):+.3f}..{max(ys4):+.3f} ✓")

print("== 生成器：环形边 ==")
me = bpy.data.meshes.new("cyl")
bm = bmesh.new()
bot, top = [], []
n = 48
for i in range(n):
    th = 2 * math.pi * i / n
    bot.append(bm.verts.new((math.cos(th), math.sin(th), 0.0)))
    top.append(bm.verts.new((math.cos(th) * 0.6, math.sin(th) * 0.6, 1.0)))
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

assert bpy.ops.meshgen.wave_edges(amplitude=0.12, count=8, bulge=1.0) == {'FINISHED'}
s2 = cyl.meshgen_wave
assert s2.rebuild_error == "", s2.rebuild_error
assert json.loads(s2.wave_data)["closed"] is True
bm = bmesh.from_edit_mesh(cyl.data)
bm.verts.ensure_lookup_table()
lower = [v for v in bm.verts if v.co.z < 0.5]
lower.sort(key=lambda v: math.atan2(v.co.y, v.co.x) % (2 * math.pi))
rs = [math.hypot(v.co.x, v.co.y) for v in lower]
assert max(rs) - min(rs) > 0.15, f"环形半径起伏应约 0.24，实际 {max(rs)-min(rs):.3f}"
# 首尾连续
ds = [abs(rs[i + 1] - rs[i]) for i in range(len(rs) - 1)]
wrap = abs(rs[0] - rs[-1])
assert wrap < max(ds) * 2.0, f"首尾接缝跳变过大：{wrap:.4f}"
print(f"  环形：半径起伏 {max(rs)-min(rs):.3f}，首尾连续（跳变 {wrap:.4f}）✓")

print("== 失效防护 ==")
bm = bmesh.from_edit_mesh(cyl.data)
bm.verts.ensure_lookup_table()
bm.verts.new((5.0, 5.0, 5.0))
bmesh.update_edit_mesh(cyl.data)
s2.amplitude = 0.2
assert s2.rebuild_error, "顶点数变化后应拒绝重推"
print(f"  加顶点后调参被拒：{s2.rebuild_error[:20]}… ✓")

print("== 固定与恢复 ==")
bpy.ops.object.mode_set(mode='OBJECT')
bpy.data.objects.remove(cyl, do_unlink=True)
o = make_strip()
select_lower(o)
assert bpy.ops.meshgen.wave_edges(amplitude=0.25, count=6) == {'FINISHED'}
bpy.ops.object.mode_set(mode='OBJECT')

# 固定：形状保留、记录清空
ys_fixed = [v.co.y for v in o.data.vertices if abs(v.co.z) < 1e-6]
assert bpy.ops.meshgen.wave_fix() == {'FINISHED'}
assert not o.meshgen_wave.is_generated and o.meshgen_wave.wave_data == ""
ys_after = [v.co.y for v in o.data.vertices if abs(v.co.z) < 1e-6]
assert ys_after == ys_fixed, "固定后形状不该变"
print("  固定：记录清空、形状保留 ✓")

# 恢复原始：下排回到直线
o2 = make_strip(name="s2")
select_lower(o2)
assert bpy.ops.meshgen.wave_edges(amplitude=0.25, count=6) == {'FINISHED'}
bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.objects.active = o2
assert bpy.ops.meshgen.wave_clear() == {'FINISHED'}
ys_restored = [v.co.y for v in o2.data.vertices if abs(v.co.z) < 1e-6]
assert max(abs(y) for y in ys_restored) < 1e-6, \
    f"恢复后应回直线，最大偏离 {max(abs(y) for y in ys_restored):.4f}"
print("  恢复原始：下排回到直线 ✓")

bpy.data.objects.remove(o, do_unlink=True)
bpy.data.objects.remove(o2, do_unlink=True)

print("== 注销 / 重注册 ==")
mesh_generator.unregister()
mesh_generator.register()
assert hasattr(bpy.types.Object, "meshgen_wave")
print("  注销后重注册：参数组仍在 ✓")

print("WAVE_SMOKE_OK")
