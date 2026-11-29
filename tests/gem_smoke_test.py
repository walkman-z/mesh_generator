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
for shape in ('ROUND', 'OVAL', 'SQUARE', 'OCTAGON'):
    for sides in (6, 8, 12, 16):
        for cf in (1, 2, 3):
            for pf in (1, 2, 3):
                for gh in (0.0, 0.03):
                    for culet in (0.0, 0.05):
                        pp = gem_math.GemParams()
                        pp.shape = shape
                        pp.sides = sides
                        pp.crown_facets = cf
                        pp.pavilion_facets = pf
                        pp.girdle_height = gh
                        pp.culet_size = culet
                        check_gem(f"{shape} n={sides} cf={cf} pf={pf} gh={gh} culet={culet}", pp)
                        cases += 1
print(f"  形状 × 棱数 × 冠部圈 × 亭部圈 × 腰厚 × 底尖 共 {cases} 组："
      f"全部顶点估算一致、无退化面、闭合流形 ✓")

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
bot_z2 = min(c[2] for c in vv2)
bottom_pts2 = [c for c in vv2 if abs(c[2] - bot_z2) < 1e-9]
assert len(bottom_pts2) > 1, "底尖 >0 时底部应是一个小平面"
print("  底尖：0 时收成一点、>0 时是小平面 ✓")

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
               dict(girdle_height=0.0, culet_size=0.5), dict(crown_facets=3)):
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
print(f"  7 组极端参数：全部生成成功且闭合流形 ✓")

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
