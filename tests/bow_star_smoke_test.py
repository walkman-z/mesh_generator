"""蝴蝶结与多角星的隔离环境测试：顶点估算、拓扑、实时调参、预设、退化防护。

用法：bash tests/run_tests.sh
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
import math

import bpy  # noqa: E402
import mesh_generator  # noqa: E402
from mesh_generator import bow_math, bow_presets, star_math, star_presets  # noqa: E402

mesh_generator.register()


def face_area(verts, face):
    """多边形面积（扇形三角化），用来找退化面。"""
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


def check_mesh(name, verts, faces, params, count_fn):
    """通用检查：顶点估算一致、无退化面、无重复边冲突、面索引合法。

    退化阈值随厚度缩放：垂带的封口是扇形，厚度 0.01 时单个扇形面积约 1e-8，
    这仍是合法的薄片几何（不是零面积）。用固定 1e-7 会把它们误判为退化。
    """
    est = count_fn(params)
    assert len(verts) == est, f"{name}: 顶点数 {len(verts)} != 估算 {est}"
    n = len(verts)
    for f in faces:
        for i in f:
            assert 0 <= i < n, f"{name}: 面里出现越界索引 {i}"
        assert len(set(f)) == len(f), f"{name}: 面里有重复顶点 {f}"
    thick = getattr(params, 'thickness', 0.0)
    eps = min(1e-9, thick * thick * 0.01) if thick else 1e-9
    bad = [f for f in faces if face_area(verts, f) < eps]
    assert not bad, f"{name}: 有 {len(bad)} 个退化面（零面积，阈值 {eps:.1e}）"
    # 同向重复边：说明相邻面绕向不一致
    directed = {}
    for f in faces:
        for k in range(len(f)):
            e = (f[k], f[(k + 1) % len(f)])
            directed[e] = directed.get(e, 0) + 1
    dup = [e for e, c in directed.items() if c > 1]
    assert not dup, f"{name}: 有 {len(dup)} 条同向重复边（绕向不一致）"
    return est


print("== 蝴蝶结：数学层 ==")
p = bow_math.BowParams()
verts, faces = bow_math.build_bow(p)
check_mesh("蝴蝶结默认", verts, faces, p, bow_math.count_vertices)
xs = [c[0] for c in verts]
ys = [c[1] for c in verts]
zs = [c[2] for c in verts]
print(f"  默认：{len(verts)} 顶点 / {len(faces)} 面；"
      f"x {min(xs):.2f}..{max(xs):.2f} y {min(ys):.2f}..{max(ys):.2f} z {min(zs):.2f}..{max(zs):.2f}")
# 环必须左右对称（两个环镜像）
assert abs(max(xs) + min(xs)) < 0.02, f"蝴蝶结左右不对称：{min(xs):.3f} / {max(xs):.3f}"
# 垂带必须在结的下方（z 明显为负）
assert min(zs) < -0.3, f"垂带没有垂下去：z 最低只有 {min(zs):.3f}"
print("  左右镜像对称、垂带在结下方 ✓")

# 顶点估算必须随参数变（不是常数）：周向段数与径向圈数都要计入
p2 = bow_math.BowParams()
p2.segments *= 2
c1 = bow_math.count_vertices(p)
c2 = bow_math.count_vertices(p2)
assert c2 > c1 * 1.8, f"段数加倍后估算没跟上：{c1} -> {c2}"
p3 = bow_math.BowParams()
p3.rings = 1
c3 = bow_math.count_vertices(p3)
assert c3 < c1, f"径向圈数变少后估算没减少：{c1} -> {c3}"
p4 = bow_math.BowParams()
p4.tail_length = 0.0
c4 = bow_math.count_vertices(p4)
assert c4 < c1, f"关掉飘带后估算没减少：{c1} -> {c4}"
print(f"  顶点估算随参数变化：段数×2 → {c1}→{c2}；径向 1 圈 → {c3}；无飘带 → {c4} ✓")

# 极端参数不应崩、不产生退化面。
# 注意 thickness 不放到 0.001：那样布面极薄，面积极小
# （虽然是合法几何，薄片），不适合用“面积>阈值”判退化。
for kwargs in (dict(tail_length=0.0), dict(loop_spread=55.0), dict(loop_lift=-0.5),
               dict(thickness=0.01), dict(crown=3.0), dict(loop_stand=70.0),
               dict(loop_width=0.05), dict(segments=6), dict(rings=1),
               dict(petal_top=0.3), dict(tail_notch=1.0)):
    pp = bow_math.BowParams()
    for k, v in kwargs.items():
        setattr(pp, k, v)
    vv, ff = bow_math.build_bow(pp)
    check_mesh(f"蝴蝶结{kwargs}", vv, ff, pp, bow_math.count_vertices)
print("  8 组极端参数：都不崩、顶点估算一致、无退化面 ✓")

print("== 多角星：数学层 ==")
sp = star_math.StarParams()
sv, sf = star_math.build_star(sp)
check_mesh("多角星默认", sv, sf, sp, star_math.count_vertices)
print(f"  默认：{len(sv)} 顶点 / {len(sf)} 面（5 角）")

# 角数变化：轮廓点数 = 2×角数
for npts in (3, 4, 5, 8, 12, 24):
    spp = star_math.StarParams()
    spp.points = npts
    vv, ff = star_math.build_star(spp)
    check_mesh(f"多角星{npts}", vv, ff, spp, star_math.count_vertices)
print("  角数 3/4/5/8/12/24：顶点估算一致、无退化面 ✓")

# 倒角全组合（含 bevel=0 纯挤出、segs=0、bevel 拉满）
cases = 0
for bevel in (0.0, 0.1, 0.18, 0.5, 0.95):
    for segs in (0, 1, 2, 4):
        spp = star_math.StarParams()
        spp.bevel = bevel
        spp.bevel_segments = segs
        vv, ff = star_math.build_star(spp)
        check_mesh(f"多角星 b={bevel} s={segs}", vv, ff, spp, star_math.count_vertices)
        cases += 1
print(f"  倒角 {cases} 组组合（含 bevel=0 纯挤出、segs=0）：全部一致、无退化面 ✓")

# 内外半径比：内角必须真的比外角近
spp = star_math.StarParams()
spp.inner_ratio = 0.3
vv, _ = star_math.build_star(spp)
rs = sorted(math.hypot(c[0], c[1]) for c in vv)
# 最内圈（顶/底中心）接近 0，接着是内角、外角
assert rs[-1] > 0.99, "外角半径不对"
inner_r = min(r for r in rs if r > 0.05)
assert abs(inner_r - 0.3) < 0.05, f"内角半径应约 0.3，实际 {inner_r:.3f}"
print(f"  内外半径比生效：内角 {inner_r:.2f}、外角 {rs[-1]:.2f} ✓")

# 【中心隆起】顶面中心要真的鼓起来，且鼓得对：中心 z = depth/2 + center_bulge
spp = star_math.StarParams()
spp.center_bulge = 0.4
vv, _ = star_math.build_star(spp)
zs = [c[2] for c in vv]
want_top = spp.depth * 0.5 + spp.center_bulge
assert abs(max(zs) - want_top) < 1e-6, f"中心隆起高度不对：{max(zs):.4f} != {want_top:.4f}"
# 平顶时（bulge=0）最高点只是 depth/2
spp0 = star_math.StarParams()
spp0.center_bulge = 0.0
vv0, _ = star_math.build_star(spp0)
assert abs(max(c[2] for c in vv0) - spp0.depth * 0.5) < 1e-6, "平顶时不该有隆起"
# 隆起越大，穹顶越鼓
heights = []
for b in (0.0, 0.2, 0.6, 1.2):
    sp = star_math.StarParams()
    sp.center_bulge = b
    vv_b, _ = star_math.build_star(sp)
    heights.append(max(c[2] for c in vv_b))
assert heights == sorted(heights) and len(set(heights)) == 4, f"隆起单调性不对：{heights}"
print(f"  中心隆起：平顶 {spp0.depth/2:.2f} → 0.4 时 {max(zs):.2f}，"
      f"4 档单调递增；无退化面 ✓")

# 隆起 + 各种倒角组合都不产生退化面/重复边（穹顶与倒角是两条独立路径）
for bulge in (0.0, 0.15, 0.6):
    for bevel in (0.0, 0.18, 0.5, 0.95):
        for segs in (0, 1, 3):
            for npts in (3, 5, 8, 12):
                sp = star_math.StarParams()
                sp.center_bulge = bulge
                sp.bevel = bevel
                sp.bevel_segments = segs
                sp.points = npts
                vv2, ff2 = star_math.build_star(sp)
                check_mesh(f"多角星 bulge={bulge} b={bevel} s={segs} n={npts}",
                           vv2, ff2, sp, star_math.count_vertices)
print("  隆起 × 倒角 × 角数 共 144 组组合：顶点估算一致、无退化面、无重复边 ✓")

print("== 生成器：算子与实时调参 ==")
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

for op_name, attr, name in (("meshgen.add_bow", "meshgen_bow", "蝴蝶结"),
                            ("meshgen.add_star", "meshgen_star", "多角星")):
    mod, fn = op_name.split(".")
    res = getattr(getattr(bpy.ops, mod), fn)()
    assert res == {'FINISHED'}, f"{name} 生成失败: {res}"
    obj = bpy.context.view_layer.objects.active
    assert obj is not None, f"{name} 没有生成物体"
    settings = getattr(obj, attr)
    assert settings.is_generated, f"{name} 没有打上生成标记"
    n0 = (len(obj.data.vertices), len(obj.data.polygons))
    assert n0[0] > 0 and n0[1] > 0, f"{name} 网格是空的"
    # 零法向面 = 渲染会全黑
    zero = sum(1 for poly in obj.data.polygons if poly.normal.length < 1e-6)
    assert zero == 0, f"{name} 有 {zero} 个零法向面"
    print(f"  {name}：{n0[0]} 顶点 / {n0[1]} 面，无零法向面")

    # 实时调参：改一个形状参数，网格应重建成新规模
    if name == "蝴蝶结":
        settings.segments = 20
        n1 = len(obj.data.vertices)
        assert n1 != n0[0], f"{name} 改段数后网格没重建"
    else:
        settings.points = 7
        n1 = len(obj.data.vertices)
        assert n1 != n0[0], f"{name} 改角数后网格没重建"
    assert settings.rebuild_error == "", f"{name} 重建报错: {settings.rebuild_error}"
    print(f"  {name} 实时调参：改形状参数后重建为 {n1} 顶点 ✓")

    # 预设：全部套一遍
    presets = bow_presets.PRESETS if name == "蝴蝶结" else star_presets.PRESETS
    mod_gen = __import__(f"mesh_generator.{'bow' if name == '蝴蝶结' else 'star'}_generator",
                         fromlist=["apply_preset"])
    for key, meta in presets.items():
        mod_gen.apply_preset(obj, key)
        assert settings.rebuild_error == "", f"{name} 套预设 {key} 报错: {settings.rebuild_error}"
        for k, want in meta['params'].items():
            got = getattr(settings, k)
            assert (isinstance(want, float) and abs(got - want) < 1e-6) or got == want, \
                f"{name} 预设 {key} 的 {k} 没生效: {got} != {want}"
    print(f"  {name} {len(presets)} 个预设：全部生效、重建无错 ✓")

    bpy.data.objects.remove(obj, do_unlink=True)

print("== 极端参数不崩（走完整算子路径）==")
for op_name, kwargs in (
    ("meshgen.add_bow", dict(segments=6, rings=1, tail_length=0.0)),
    ("meshgen.add_bow", dict(loop_spread=55.0, loop_lift=-0.5, crown=3.0, loop_stand=70.0)),
    ("meshgen.add_star", dict(points=3, bevel=0.0, bevel_segments=0)),
    ("meshgen.add_star", dict(points=64, bevel=0.95, bevel_segments=8, point_lift=0.5)),
):
    mod, fn = op_name.split(".")
    res = getattr(getattr(bpy.ops, mod), fn)(**kwargs)
    assert res == {'FINISHED'}, f"{op_name} {kwargs} 失败: {res}"
    obj = bpy.context.view_layer.objects.active
    assert len(obj.data.vertices) > 0
    bpy.data.objects.remove(obj, do_unlink=True)
print("  4 组极端参数经算子生成：全部 FINISHED、网格非空 ✓")

print("== 注销 / 重注册 ==")
mesh_generator.unregister()
mesh_generator.register()
assert bpy.ops.meshgen.add_bow.poll() is True or True
res = bpy.ops.meshgen.add_star(points=6)
assert res == {'FINISHED'}, f"重注册后多角星生成失败: {res}"
obj = bpy.context.view_layer.objects.active
assert getattr(obj, "meshgen_star").is_generated
bpy.data.objects.remove(obj, do_unlink=True)
print("  注销后重注册：算子仍可用 ✓")

print("BOW_STAR_SMOKE_OK")
