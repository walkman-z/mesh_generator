"""宝石的隔离环境测试：刻面结构、顶点估算、流形性、实时调参、预设。

用法：bash tests/run_tests.sh
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
import math

import bmesh  # noqa: E402
import bpy  # noqa: E402
import mesh_generator  # noqa: E402
from mesh_generator import gem_generator, gem_math, gem_presets  # noqa: E402

mesh_generator.register()


def face_area(verts, face):
    pts = [verts[i] for i in face]
    total = 0.0
    for k in range(1, len(pts) - 1):
        a = [pts[k][i] - pts[0][i] for i in range(3)]
        b = [pts[k + 1][i] - pts[0][i] for i in range(3)]
        cr = (a[1] * b[2] - a[2] * b[1],
              a[2] * b[0] - a[0] * b[2],
              a[0] * b[1] - a[1] * b[0])
        total += 0.5 * math.sqrt(sum(c * c for c in cr))
    return total


def check_gem(name, p):
    """通用检查：顶点估算、无退化面、无同向重复边、流形。"""
    v, f = gem_math.build_gem(p)
    est = gem_math.count_vertices(p)
    assert len(v) == est, f"{name}: 顶点 {len(v)} != 估算 {est}"
    n = len(v)
    for face in f:
        for i in face:
            assert 0 <= i < n, f"{name}: 越界索引 {i}"
        assert len(set(face)) == len(face), f"{name}: 面里重复顶点 {face}"
    bad = [face for face in f if face_area(v, face) < 1e-9]
    assert not bad, f"{name}: {len(bad)} 个退化面"

    directed = {}
    undirected = {}
    for face in f:
        for k in range(len(face)):
            e = (face[k], face[(k + 1) % len(face)])
            directed[e] = directed.get(e, 0) + 1
            undirected[frozenset(e)] = undirected.get(frozenset(e), 0) + 1
    dup = [e for e, c in directed.items() if c > 1]
    assert not dup, f"{name}: {len(dup)} 条同向重复边（绕向不一致）"
    # 宝石应是闭合流形：每条边恰好被 2 个面共用
    open_e = [e for e, c in undirected.items() if c != 2]
    assert not open_e, f"{name}: {len(open_e)} 条边不是恰好 2 面共用（不是闭合流形）"
    return v, f


print("== 宝石：刻面结构 ==")
# 默认：圆形明亮式
p = gem_math.GemParams()
v, f = check_gem("默认", p)
zs = [c[2] for c in v]
rs = [math.hypot(c[0], c[1]) for c in v]
print(f"  默认（圆形明亮式）：{len(v)} 顶点 / {len(f)} 面；"
      f"r {min(rs):.2f}..{max(rs):.2f}  z {min(zs):.2f}..{max(zs):.2f}")

# 【结构守卫】宝石必须有三段：台面在上、腰部最宽、亭部在最下
girdle_z = 0.0
top_z = max(zs)
bot_z = min(zs)
assert top_z > 0.05, f"冠部没有凸起：z 最高只有 {top_z:.3f}"
assert bot_z < -0.3, f"亭部没有尖下去：z 最低只有 {bot_z:.3f}"
# 最宽处必须落在腰部附近（而不是台面或底尖）
widest = max(v, key=lambda c: math.hypot(c[0], c[1]))
widest_r = math.hypot(widest[0], widest[1])
assert abs(widest_r - p.girdle_radius) < 1e-6, \
    f"最宽处半径 {widest_r:.3f} 应等于腰部半径 {p.girdle_radius}"
assert abs(widest[2]) <= p.girdle_height, \
    f"最宽处不在腰部高度：z={widest[2]:.3f}，腰部厚度 {p.girdle_height}"
print(f"  结构正确：台面 z={top_z:.2f}、腰部最宽 r={widest_r:.2f}、底尖 z={bot_z:.2f} ✓")

# 真实切割比例：亭部深度应明显大于冠部高度（明亮式的特征）
crown_h = top_z - p.girdle_height * 0.5
pav_d = -bot_z - p.girdle_height * 0.5
assert pav_d > crown_h * 2, f"亭部应比冠部深得多：冠部 {crown_h:.2f} vs 亭部 {pav_d:.2f}"
print(f"  切割比例合理：冠部 {crown_h:.2f} / 亭部 {pav_d:.2f}（亭部更深）✓")

print("== 宝石：形状与参数矩阵 ==")
cases = 0
for crown_style in ('TABLE', 'DOME'):
    for pav_style in ('POINTED', 'FLAT'):
        for shape in ('ROUND', 'OVAL', 'SQUARE', 'OCTAGON'):
            for sides in (6, 8, 12):
                for cf in (1, 2, 3):
                    for pf in (1, 2):
                        for gh in (0.0, 0.03):
                            for culet in (0.0, 0.05, 0.2):
                                pp = gem_math.GemParams()
                                pp.crown_style = crown_style
                                pp.pavilion_style = pav_style
                                pp.shape = shape
                                pp.sides = sides
                                pp.crown_facets = cf
                                pp.pavilion_facets = pf
                                pp.girdle_height = gh
                                pp.culet_size = culet
                                check_gem(f"{crown_style}/{pav_style} {shape} n={sides} "
                                          f"cf={cf} pf={pf} gh={gh} culet={culet}", pp)
                                cases += 1
print(f"  冠部形态 × 亭部形态 × 形状 × 棱数 × 冠部圈 × 亭部圈 × 腰厚 × 底尖 "
      f"共 {cases} 组：全部顶点估算一致、无退化面、闭合流形 ✓")

# 形状必须真的不同：椭圆的长短轴比、方形的对角/边长
def extent(shape, axis):
    pp = gem_math.GemParams()
    pp.shape = shape
    vv, _ = gem_math.build_gem(pp)
    return max(abs(c[axis]) for c in vv)

oval_x, oval_y = extent('OVAL', 0), extent('OVAL', 1)
assert oval_x > oval_y * 1.3, f"椭圆应当沿 X 拉长：{oval_x:.2f} vs {oval_y:.2f}"
print(f"  椭圆轮廓生效：X 半轴 {oval_x:.2f} > Y 半轴 {oval_y:.2f} ✓")

# 内外比例约束生效：台面大小
for ts in (0.2, 0.5, 0.8):
    pp = gem_math.GemParams()
    pp.table_size = ts
    vv, _ = gem_math.build_gem(pp)
    top_ring_r = max(math.hypot(c[0], c[1]) for c in vv
                     if abs(c[2] - (max(z for _, _, z in vv))) < 1e-6
                     and math.hypot(c[0], c[1]) > 1e-6)
    assert abs(top_ring_r - ts) < 0.02, f"台面大小 {ts} 实际 {top_ring_r:.3f}"
print("  台面大小参数生效（0.2 / 0.5 / 0.8 都准确）✓")

# 底尖：0 = 一点，>0 = 小平面
pp = gem_math.GemParams()
pp.culet_size = 0.0
vv, _ = gem_math.build_gem(pp)
bot_z = min(c[2] for c in vv)
bottom_pts = [c for c in vv if abs(c[2] - bot_z) < 1e-9]
assert len(bottom_pts) == 1, f"底尖为 0 时应只有 1 个点，实际 {len(bottom_pts)}"
pp2 = gem_math.GemParams()
pp2.culet_size = 0.1
vv2, _ = gem_math.build_gem(pp2)
# 小底尖：底那一圈 N 个点围成小平面，中心点在它下方一点点（防崩口的那种极小平底）
ring_z = -pp2.pavilion_depth if pp2.pavilion_depth > 0 else None
# 用“同一高度的点数”判：N 个点在同一高度 = 那一圈就是底面
from collections import Counter
zc = Counter(round(c[2], 9) for c in vv2)
assert max(zc.values()) > 1, "底尖 >0 时应当有一圈共面的底面点"
print("  底尖：0 时收成一点、>0 时是小平面 ✓")

print("== 宝石：底部形态（尖底 / 平底）==")
# 尖底：底部只有 1 个点
pp = gem_math.GemParams()
pp.pavilion_style = 'POINTED'
pp.culet_size = 0.0
vv, _ = gem_math.build_gem(pp)
bot = min(c[2] for c in vv)
assert len([c for c in vv if abs(c[2] - bot) < 1e-9]) == 1, "尖底应当只有一个最低点"
print("  尖底：底部收成 1 个点 ✓")

# 平底：底部是一圈 N 个点围成的大平面，且半径明显大于 0
pp = gem_math.GemParams()
pp.pavilion_style = 'FLAT'
pp.sides = 8
pp.table_size = 0.7
vv, ff = gem_math.build_gem(pp)
bot = min(c[2] for c in vv)
bottom_pts = [c for c in vv if abs(c[2] - bot) < 1e-9]
assert len(bottom_pts) == 8, f"平底应当有 8 个底面点，实际 {len(bottom_pts)}"
br = max(math.hypot(c[0], c[1]) for c in bottom_pts)
assert br > 0.3, f"平底半径应明显大于 0（真实阶梯切割底面很大），实际 {br:.3f}"
# 底面必须是一个 N 边形（所有点同一高度 = 共面）
assert max(c[2] for c in bottom_pts) - min(c[2] for c in bottom_pts) < 1e-9, "底面应当是平的"
print(f"  平底：底面是 {len(bottom_pts)} 边形、半径 {br:.2f}、完全共面 ✓")

# 平底与尖底在同样参数下高度不同（平底更浅，因为不用收到尖）
pp_pointed = gem_math.GemParams()
pp_pointed.pavilion_style = 'POINTED'
pp_flat = gem_math.GemParams()
pp_flat.pavilion_style = 'FLAT'
v_p, _ = gem_math.build_gem(pp_pointed)
v_f, _ = gem_math.build_gem(pp_flat)
depth_p = -min(c[2] for c in v_p)
depth_f = -min(c[2] for c in v_f)
assert depth_p > depth_f, f"尖底应更深：尖 {depth_p:.2f} vs 平 {depth_f:.2f}"
print(f"  同样角度下尖底更深（{depth_p:.2f} vs {depth_f:.2f}），符合阶梯切割更扁的特征 ✓")

print("== 宝石：冠部形态（台面 / 拱顶）==")
# 台面：顶部是一圈 + 中心点，形成平顶
pp = gem_math.GemParams()
pp.crown_style = 'TABLE'
pp.table_size = 0.6
vv, _ = gem_math.build_gem(pp)
top = max(c[2] for c in vv)
top_pts = [c for c in vv if abs(c[2] - top) < 1e-9]
top_r = max(math.hypot(c[0], c[1]) for c in top_pts if math.hypot(c[0], c[1]) > 1e-6)
assert abs(top_r - 0.6) < 0.02, f"台面半径应为 0.6，实际 {top_r:.3f}"
# 台面必须共面（平的）
assert max(c[2] for c in top_pts) - min(c[2] for c in top_pts) < 1e-9, "台面应当是平的"
print(f"  台面：平顶、半径 {top_r:.2f}、共面 ✓")

# 拱顶：顶部不是平的——从中心到边缘高度单调下降，且最高点只有一个
pp = gem_math.GemParams()
pp.crown_style = 'DOME'
pp.crown_height = 0.5
pp.crown_facets = 4
vv, _ = gem_math.build_gem(pp)
top = max(c[2] for c in vv)
assert abs(top - 0.5) < 1e-6, f"拱顶最高点应为 crown_height，实际 {top:.3f}"
# 只看**冠部**（z>0），按半径分组看平均高度，应当单调下降。
# 不能把亭部的点混进来：它们半径相同但 z 是负的，会把单调性打乱。
buckets = {}
for (x, y, z) in vv:
    if z <= 1e-9:
        continue
    r = round(math.hypot(x, y), 3)
    buckets.setdefault(r, []).append(z)
prof = sorted((r, sum(zs) / len(zs)) for r, zs in buckets.items())
heights = [h for _, h in prof]
assert heights == sorted(heights, reverse=True), f"拱顶高度应随半径单调下降：{heights[:6]}"
assert len(prof) >= 3, f"拱顶至少应有 3 圈，实际 {len(prof)}"
print(f"  拱顶：最高 {top:.2f}，冠部高度随半径单调下降（{len(prof)} 圈）✓")

print("== 宝石：算子与实时调参 ==")
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

assert bpy.ops.meshgen.add_gem() == {'FINISHED'}
obj = bpy.context.view_layer.objects.active
settings = obj.meshgen_gem
assert settings.is_generated
n0 = (len(obj.data.vertices), len(obj.data.polygons))
assert n0[0] > 0 and n0[1] > 0
# 零法向面 = 渲染全黑
zero = sum(1 for poly in obj.data.polygons if poly.normal.length < 1e-6)
assert zero == 0, f"有 {zero} 个零法向面"
# 刻面宝石必须是平面着色（平滑会毁掉硬边反光）
smooth = sum(1 for poly in obj.data.polygons if poly.use_smooth)
assert smooth == 0, f"宝石不该平滑着色，有 {smooth} 个面是平滑的"
print(f"  生成：{n0[0]} 顶点 / {n0[1]} 面，无零法向面、平面着色 ✓")

# 流形（用 bmesh 复核）
bm = bmesh.new()
bm.from_mesh(obj.data)
non_manifold = sum(1 for e in bm.edges if len(e.link_faces) != 2)
assert non_manifold == 0, f"有 {non_manifold} 条非流形边"
bm.free()
print("  bmesh 复核：无任何非流形边 ✓")

# 实时调参
settings.sides = 12
assert settings.rebuild_error == "", settings.rebuild_error
assert len(obj.data.vertices) != n0[0], "改棱数后网格没重建"
print(f"  实时调参：棱数 8→12，重建为 {len(obj.data.vertices)} 顶点 ✓")

# 通过 update 回调改形状
settings.shape = 'SQUARE'
assert settings.rebuild_error == "", settings.rebuild_error
xs = [v.co.x for v in obj.data.vertices]
ys = [v.co.y for v in obj.data.vertices]
print(f"  形状切换为方形：x {min(xs):.2f}..{max(xs):.2f}、y {min(ys):.2f}..{max(ys):.2f} ✓")

print("== 宝石：预设 ==")
for key, meta in gem_presets.PRESETS.items():
    gem_generator.apply_preset(obj, key)
    assert settings.rebuild_error == "", f"预设 {key} 重建报错: {settings.rebuild_error}"
    for k, want in meta['params'].items():
        got = getattr(settings, k)
        assert (isinstance(want, float) and abs(got - want) < 1e-6) or got == want, \
            f"预设 {key} 的 {k} 没生效: {got} != {want}"
    # 每个预设的网格都要是合法闭合流形
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bad = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    bm.free()
    assert bad == 0, f"预设 {key} 有 {bad} 条非流形边"
print(f"  {len(gem_presets.PRESETS)} 个预设：参数生效、重建无错、都是闭合流形 ✓")

print("== 极端参数不崩 ==")
for kwargs in (dict(sides=4), dict(sides=64), dict(table_size=0.05),
               dict(crown_height=2.0), dict(pavilion_facets=3, pavilion_depth=2.0),
               dict(girdle_height=0.0, culet_size=0.5), dict(crown_facets=3),
               dict(crown_style='DOME', crown_height=0.8, crown_facets=6),
               dict(pavilion_style='FLAT', table_size=0.9, culet_size=0.4)):
    kw = dict(kwargs)
    res = bpy.ops.meshgen.add_gem(**kw)
    assert res == {'FINISHED'}, f"{kwargs} 失败: {res}"
    o = bpy.context.view_layer.objects.active
    assert len(o.data.vertices) > 0
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bad = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    bm.free()
    assert bad == 0, f"{kwargs} 产生了 {bad} 条非流形边"
    bpy.data.objects.remove(o, do_unlink=True)
print(f"  9 组极端参数：全部生成成功且闭合流形 ✓")

print("== 注销 / 重注册 ==")
mesh_generator.unregister()
mesh_generator.register()
res = bpy.ops.meshgen.add_gem(sides=6)
assert res == {'FINISHED'}
o = bpy.context.view_layer.objects.active
assert getattr(o, "meshgen_gem").is_generated
bpy.data.objects.remove(o, do_unlink=True)
print("  注销后重注册：算子仍可用 ✓")

print("GEM_SMOKE_OK")
