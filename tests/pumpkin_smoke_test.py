"""南瓜的隔离环境测试：拓扑、顶点估算、形状特征、实时调参、预设、极值。

用法：bash tests/run_tests.sh
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
import math

import bmesh  # noqa: E402
import bpy  # noqa: E402
import mesh_generator  # noqa: E402
from mesh_generator import pumpkin_generator, pumpkin_math, pumpkin_presets  # noqa: E402

mesh_generator.register()


def face_area(verts, face):
    pts = [verts[i] for i in face]
    if len(pts) < 3:
        return 0.0
    total = 0.0
    for k in range(1, len(pts) - 1):
        a = [pts[k][i] - pts[0][i] for i in range(3)]
        b = [pts[k + 1][i] - pts[0][i] for i in range(3)]
        cr = (a[1] * b[2] - a[2] * b[1],
              a[2] * b[0] - a[0] * b[2],
              a[0] * b[1] - a[1] * b[0])
        total += 0.5 * math.sqrt(sum(c * c for c in cr))
    return total


def volume(verts, faces):
    total = 0.0
    for f in faces:
        for k in range(1, len(f) - 1):
            a, b, c = verts[f[0]], verts[f[k]], verts[f[k + 1]]
            total += (a[0] * (b[1] * c[2] - b[2] * c[1])
                      - a[1] * (b[0] * c[2] - b[2] * c[0])
                      + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
    return total


def check_mesh(name, verts, faces, params, count_fn):
    est = count_fn(params)
    assert len(verts) == est, f"{name}: 顶点 {len(verts)} != 估算 {est}"
    n = len(verts)
    for f in faces:
        assert len(f) >= 3, f"{name}: 有 {len(f)} 个顶点的面（无效）"
        for i in f:
            assert 0 <= i < n, f"{name}: 越界索引 {i}"
        assert len(set(f)) == len(f), f"{name}: 面里有重复顶点 {f}"
    bad = [f for f in faces if face_area(verts, f) < 1e-12]
    assert not bad, f"{name}: {len(bad)} 个退化面"
    directed, und = {}, {}
    for f in faces:
        for k in range(len(f)):
            e = (f[k], f[(k + 1) % len(f)])
            directed[e] = directed.get(e, 0) + 1
            und[frozenset(e)] = und.get(frozenset(e), 0) + 1
    dup = [e for e, c in directed.items() if c > 1]
    assert not dup, f"{name}: {len(dup)} 条同向重复边"
    nonman = [e for e, c in und.items() if c != 2]
    assert not nonman, f"{name}: {len(nonman)} 条非流形边"
    vol = volume(verts, faces)
    assert vol > 0, f"{name}: 体积 {vol:.5f} 应为正（面朝外）"
    return est


print("== 数学层：拓扑 ==")
p = pumpkin_math.PumpkinParams()
v, f = pumpkin_math.build_pumpkin(p)
check_mesh("南瓜 默认", v, f, p, pumpkin_math.count_vertices)
print(f"  默认：{len(v)} 顶点 / {len(f)} 面，全流形、无退化、法线朝外 ✓")

# 形状特征：赤道半径约等于设定值、总高约等于设定值
r_xy = [math.hypot(c[0], c[1]) for c in v]
zs = [c[2] for c in v]
assert abs(max(r_xy) - p.radius) < p.radius * 0.25, \
    f"赤道半径应约 {p.radius}，实际 {max(r_xy):.3f}"
assert max(zs) > p.height * 0.5, f"瓜蒂应高出瓜身：最高 {max(zs):.2f}"
print(f"  形状：赤道半径 {max(r_xy):.2f}（设定 {p.radius}）、最高点 {max(zs):.2f} ✓")

# 瓣确实存在：同一高度上半径随角度起伏
ring_z = [c[2] for c in v]
zmid = sum(ring_z) / len(ring_z)
band = [math.hypot(c[0], c[1]) for c in v if abs(c[2] - 0.0) < 0.05]
assert band and (max(band) - min(band)) > p.radius * p.lobe_depth * 0.5, \
    f"赤道处应有瓣的起伏，实际半径差 {max(band) - min(band):.4f}"
print(f"  分瓣：赤道处半径起伏 {max(band) - min(band):.3f}（瓣沟深度设定 {p.lobe_depth}）✓")

print("== 数学层：参数矩阵 ==")
cases = 0
for lobes in (3, 8, 16, 32):
    for depth in (0.0, 0.25):
        for stem in (True, False):
            for belly in (0.3, 0.9):
                pp = pumpkin_math.PumpkinParams()
                pp.lobes = lobes
                pp.lobe_depth = depth
                pp.show_stem = stem
                pp.belly = belly
                pp.segments = max(24, lobes * 4)
                vv, ff = pumpkin_math.build_pumpkin(pp)
                check_mesh(f"南瓜 lobes={lobes} d={depth} stem={stem} b={belly}",
                           vv, ff, pp, pumpkin_math.count_vertices)
                cases += 1
print(f"  瓣数 × 沟深 × 瓜蒂 × 饱满度 共 {cases} 组全通过 ✓")

print("== 生成器：算子、实时调参、预设 ==")
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

assert bpy.ops.meshgen.add_pumpkin() == {'FINISHED'}, "南瓜生成失败"
obj = bpy.context.view_layer.objects.active
settings = obj.meshgen_pumpkin
assert settings.is_generated
n0 = len(obj.data.vertices)
bm = bmesh.new()
bm.from_mesh(obj.data)
nonman = sum(1 for e in bm.edges if len(e.link_faces) != 2)
bm.free()
assert nonman == 0, f"南瓜有 {nonman} 条非流形边"
print(f"  南瓜：{n0} 顶点，无飞枕形边")

# 瓣数只改变环向起伏、不改变顶点数，所以用**形状**验证重建
before = [tuple(round(c, 6) for c in vv.co) for vv in obj.data.vertices]
settings.lobes = 14
assert settings.rebuild_error == "", settings.rebuild_error
after = [tuple(round(c, 6) for c in vv.co) for vv in obj.data.vertices]
assert before != after, "改瓣数后网格没有变化（没重建）"
# 注意：段的实际取值会随瓣数提高下限（每瓣至少 10 段），所以顶点数可能变。

# 再改 segments（这个会改变顶点数）
settings.segments = 128
assert settings.rebuild_error == "", settings.rebuild_error
assert len(obj.data.vertices) > n0, "改环向段数后顶点数应增加"
print(f"  实时调参：改瓣数形状变化、改段数重建为 {len(obj.data.vertices)} 顶点 ✓")

for key, meta in pumpkin_presets.PRESETS.items():
    pumpkin_generator.apply_preset(obj, key)
    assert settings.rebuild_error == "", f"预设 {key} 报错"
    for k, want in meta['params'].items():
        got = getattr(settings, k)
        ok = (isinstance(want, float) and abs(got - want) < 1e-6) or got == want
        assert ok, f"预设 {key} 的 {k} 没生效: {got} != {want}"
print(f"  {len(pumpkin_presets.PRESETS)} 个预设：全部生效 ✓")
bpy.data.objects.remove(obj, do_unlink=True)

print("== 极端参数不崩 ==")
for kw in (dict(lobes=3, segments=16, rings=6),
           dict(lobes=64, segments=256),
           dict(lobe_depth=0.0, top_dip=0.0, bottom_dip=0.0),
           dict(show_stem=False, belly=0.05),
           dict(radius=0.05, height=0.05),
           dict(lobe_twist=90.0, stem_bend=1.0)):
    res = bpy.ops.meshgen.add_pumpkin(**kw)
    assert res == {'FINISHED'}, f"极端参数 {kw} 失败: {res}"
    o = bpy.context.view_layer.objects.active
    assert len(o.data.vertices) > 0
    bpy.data.objects.remove(o, do_unlink=True)
print("  6 组极端参数：全部生成成功 ✓")

print("== 注销 / 重注册 ==")
mesh_generator.unregister()
mesh_generator.register()
assert hasattr(bpy.types.Object, "meshgen_pumpkin"), "注销后重注册缺少参数组"
print("  注销后重注册：参数组还在 ✓")

print("PUMPKIN_SMOKE_OK")
