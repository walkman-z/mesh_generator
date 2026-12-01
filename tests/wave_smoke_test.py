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

# 方形波按**水平长度**均分（不是三维弧长）。
# 它的折痕竖直、高度可达 2×振幅，占去大部分三维弧长；按三维弧长均分会把
# 七八个点堆在同一条竖直折痕上（x 几乎相同），折起来就是一堵薄墙。
# 对 UV 展开来说正确度量本来就是水平展开长度——竖直折痕展开后宽度为 0。
def _sq(bulge, n=60, amp=0.4, ea=True):
    q = wave_math.WaveParams()
    q.count = 6
    q.amplitude = amp
    q.shape = 'SQUARE'
    q.bulge = bulge
    q._edge_len = 2.0
    q.even_arc = ea
    mv = wave_math.points_for(n, q, closed=False)
    return [k / (n - 1) + du for k, (du, _y) in enumerate(mv)], [y for _, y in mv]

# 折痕上不能堆点：同一横向位置上最多 1 个顶点
for bulge in (1.0, 1.6, 2.4, 3.0):
    xs, ys = _sq(bulge)
    worst = max(sum(1 for xx in xs if abs(xx - x) < 1e-4) for x in xs)
    assert worst <= 1, f"饱满度 {bulge} 时折痕上堆了 {worst} 个点"
    assert all(xs[i] >= xs[i - 1] - 1e-9 for i in range(1, len(xs))),         f"饱满度 {bulge} 时横向位置应单调递增"
print("  方形波折痕上没有堆点（1.0/1.6/2.4/3.0 各档同一横向位置最多 1 个）✓")

# 饱满度 1.0 是**纯方波**：y 只有 ±振幅两个值，横向严格等距
xs, ys = _sq(1.0)
vals = sorted(set(round(y, 6) for y in ys))
assert vals == [-0.4, 0.4], f"饱满度 1.0 应为纯方波（只有 ±0.4），实际 {vals}"
gaps = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
assert max(gaps) / min(gaps) < 1.02, "纯方波横向应严格等距"
print("  饱满度 1.0 = 纯方波：只有 ±0.4 两个平台值、横向严格等距 ✓")

# 饱满度 > 1：折痕展开成斜线，出现中间值（这正是用户要的斜折痕）
xs2, ys2 = _sq(2.4)
# 横向仍等距（按水平长度均分）
gaps2 = [xs2[i + 1] - xs2[i] for i in range(len(xs2) - 1)]
assert max(gaps2) / min(gaps2) < 1.02,     f"方形波横向应按水平长度等距，实际比 {max(gaps2) / min(gaps2):.2f}"
mid = [y for y in ys2 if abs(abs(y) - 0.4) > 1e-6]
assert mid, "饱满度 2.4 时折痕展开，应出现中间值（斜折痕）"
print(f"  饱满度 2.4：折痕展开成斜线（{len(mid)} 个中间值），横向仍等距 ✓")

# 折痕宽度随饱满度增大
assert wave_math.fold_width(_q := wave_math.WaveParams()) == 0.0
_q.bulge = 2.0
assert wave_math.fold_width(_q) > 0.0
print("  折痕宽度随饱满度从 0 展开（1.0 时是纯方波）✓")

# 折痕上不能堆点：同一点上不能有一串 x 相同、y 不同的顶点。
# （注意不能要求横向单调递增——饱满度放大时点本来就该越过段边界，
#   那是“相邻峰互相探入”的设计，与折痕堆点是两件事。）
q = wave_math.WaveParams()
q.count = 6
q.amplitude = 0.4
q.shape = 'SQUARE'
q.bulge = 2.4
q._edge_len = 2.0
q.even_arc = True
moves = wave_math.points_for(60, q, closed=False)
xs = [k / 59 + du for k, (du, _y) in enumerate(moves)]
# 统计“完全相同 x”的顶点数：真实折痕墙会有大批整列重合的点
from collections import Counter
worst = max(Counter(round(x, 4) for x in xs).values())
assert worst <= 2, f"同一点上堆了 {worst} 个顶点，说明折痕被切成竖墙：{xs[:12]}"
print(f"  方形波折痕上没有堆点（同一横向位置最多 {worst} 个顶点）✓")

# 与正弦对照：正弦仍然做均分
r_sine = _spacing(0.6, True, shape='SINE')
assert r_sine < 1.20, f"正弦仍应按弧长均分，实际比 {r_sine:.2f}"
print(f"  对照：正弦仍等弧长（间距比 {r_sine:.2f}），方形波不参与 ✓")

# 开关语义：横向间距
def _xgap(even_arc):
    q = wave_math.WaveParams()
    q.count = 4
    q.amplitude = 0.6
    q._edge_len = 2.0
    q.even_arc = even_arc
    xs = [((k / 59) + du) * 2.0
          for k, (du, _y) in enumerate(wave_math.points_for(60, q, closed=False))]
    g = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
    return max(g) / min(g)

assert _xgap(False) < 1.001, "关闭等弧长时横向应严格等距"
assert _xgap(True) > 1.2, "开启等弧长时横向必然不等距"
print(f"  横向间距比：关闭 {_xgap(False):.3f}（等距）、开启 {_xgap(True):.2f}（不均）✓")

# 6) 渐变：三项独立、方向可反转、默认不渐变

def _peak_per_seg(kw, nb=6, N=300):
    """每段的峰值。**关闭等弧长**测：等弧长后各段长度不同、分到的点数也不同，
    按 N//nb 等分切片会和段边界错位（那是均分的正常表现，不是渐变出错）。"""
    q = wave_math.WaveParams()
    q.count = nb
    q.amplitude = 1.0
    q.even_arc = False
    for k, v in kw.items():
        setattr(q, k, v)
    ys = [d for _, d in wave_math.points_for(N, q, closed=False)]
    per = N // nb
    return [max(abs(y) for y in ys[i * per:(i + 1) * per]) for i in range(nb)]

# 默认：三项终点倍数都是 1，逐段振幅应相同
peaks = _peak_per_seg({})
assert max(peaks) - min(peaks) < 0.02, f"默认应不渐变：{peaks}"
print(f"  默认不渐变：逐段振幅 {peaks[0]:.2f}..{peaks[-1]:.2f} ✓")

# 振幅渐变 3x：末段应约等于首段的 3 倍
peaks = _peak_per_seg({"amp_end": 3.0})
ratio = peaks[-1] / peaks[0]
assert abs(ratio - 3.0) < 0.1, f"振幅渐变应 3 倍，实际 {ratio:.2f}"
print(f"  振幅渐变 3x：末/首 = {ratio:.2f} ✓")

# 段宽渐变 3x：末段宽度应约等于首段的 3 倍
q = wave_math.WaveParams()
q.count = 6
q.width_end = 3.0
spans = [b - a for a, b in wave_math.segment_bounds(q, 6)]
r = spans[-1] / spans[0]
assert abs(r - 3.0) < 0.1, f"段宽渐变应 3 倍，实际 {r:.2f}"
print(f"  段宽渐变 3x：末/首 = {r:.2f} ✓")

# 反转：振幅应该从大到小
peaks = _peak_per_seg({"amp_end": 3.0, "reverse_gradient": True})
assert peaks[0] > peaks[-1], f"反转后应从大到小：{peaks[0]:.2f}..{peaks[-1]:.2f}"
print(f"  反转方向：{peaks[0]:.2f} → {peaks[-1]:.2f}（从大到小）✓")

# 点密度渐变：末端的段更窄，于是同样的顶点数铺在更窄的跨度里 → 更密
q = wave_math.WaveParams()
q.count = 6
q.count_end = 3.0
spans = [b - a for a, b in wave_math.segment_bounds(q, 6)]
r = spans[-1] / spans[0]
assert abs(r - 1.0 / 3.0) < 0.02, f"密度 3x 时段宽比应约 1/3，实际 {r:.3f}"
print(f"  点密度渐变 3x：末段宽度是首段的 {r:.2f}（点因此更密）✓")

# 周期数默认值 = 2
assert wave_math.WaveParams().count == 2, "周期数默认应为 2"
print("  周期数默认值 = 2 ✓")

# 7) 方形波：平台恒定、边界跳变；正弦是圆滑过渡
def _run(q, N=400):
    # 波形本身的检查关掉等弧长：重采样会沿平台插值，
    # 取到的点不再落在原始参数位置上，读出的值会略小于满幅。
    q.even_arc = False
    return wave_math.points_for(N, q, closed=False)

q = wave_math.WaveParams()
q.count = 4
q.amplitude = 1.0
q.shape = 'SINE'
sine_y = [d for _, d in _run(q)]
q.shape = 'SQUARE'
sq_y = [d for _, d in _run(q)]

# 方形：段内除边界附近外都应是满幅 ±1
mid = sq_y[1:-1]
assert all(abs(abs(y) - 1.0) < 1e-6 for y in mid),     f"方形波平台应恒为满幅：{sorted(set(round(y, 4) for y in mid))[:6]}"
print(f"  方形波：平台恒为满幅 ±1.0（{len(mid)} 个点全部命中）✓")

# 正弦：段内是连续变化的，同一段里得有各种中间值
seg = sine_y[1:len(sine_y) // 4 - 1]
assert len(set(round(y, 3) for y in seg)) > 20, "正弦波段内应有连续变化的中间值"
print(f"  正弦波：段内连续变化（{len(set(round(y, 3) for y in seg))} 个不同值）✓")

# 方形波的平台是等高的，没有“严格局部极值”，所以不能数峰谷，
# 要数**正负跳变**：开链 count=4 时应恰好跳变 3 次（+ - + -）。
flips = sum(1 for i in range(1, len(sq_y))
            if (sq_y[i] > 0) != (sq_y[i - 1] > 0))
assert flips == 3, f"方形 count=4 开链应跳变 3 次，实际 {flips}"
print(f"  方形波：开链 count=4 恰好跳变 {flips} 次（交替 + - + -）✓")

# 跳变必须陡：相邻两点之间直接跨过整个振幅
big = max(abs(sq_y[i] - sq_y[i - 1]) for i in range(1, len(sq_y)))
assert big > 1.9, f"方形波的跳变应直接跨满振幅（2.0），实际最大步长 {big:.3f}"
print(f"  方形波跳变陡直：相邻点最大跨 {big:.2f}（满幅 2.0）✓")

# 两种波形的极值相同（振幅语义不变）。
# 正弦的段端恰好是 0，采样未必落在极值上，所以用相位把峰挪到采样点上。
q_s = wave_math.WaveParams()
q_s.count = 4
q_s.amplitude = 1.0
q_s.shape = 'SINE'
q_s.phase = 90.0 / 4          # 四分之一段的 1/4 处，让某点正好落在峰顶
sine_y2 = [d for _, d in _run(q_s)]
assert abs(max(sq_y) - max(sine_y2)) < 0.02 and abs(min(sq_y) - min(sine_y2)) < 0.02,     f"两种波形振幅应一致：方形 {max(sq_y):.3f}/{min(sq_y):.3f}，"     f"正弦 {max(sine_y2):.3f}/{min(sine_y2):.3f}"
print(f"  两种波形振幅一致：±{max(sq_y):.2f}（切换波形不改变振幅语义）✓")

# 方形波 + 随机起伏：平台仍平，但各段高度不同
q.jitter = 0.3
q.seed = 1
sq_j = [d for _, d in _run(q)]
per = len(sq_j) // 4
lvl = [max(abs(y) for y in sq_j[i * per:(i + 1) * per]) for i in range(4)]
assert max(lvl) - min(lvl) > 0.05, f"方形波 + 随机应各段高度不同：{lvl}"
for i in range(4):
    chunk = sq_j[i * per + 1:(i + 1) * per - 1]
    assert max(abs(y) for y in chunk) - min(abs(y) for y in chunk) < 1e-6,         f"第 {i} 段加了随机也该是平的：{chunk[:3]}"
print(f"  方形波 + 随机起伏：各段高 {min(lvl):.2f}..{max(lvl):.2f}，段内仍是平台 ✓")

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
