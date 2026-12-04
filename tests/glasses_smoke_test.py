"""眼镜的隔离环境测试：拓扑、顶点估算、实时调参、预设、极值。

用法：bash tests/run_tests.sh
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
import math

import bmesh  # noqa: E402
import bpy  # noqa: E402
import mesh_generator  # noqa: E402
from mesh_generator import glasses_generator, glasses_math, glasses_presets  # noqa: E402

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
    assert vol > 0, f"{name}: 体积 {vol:.6f} 应为正（面朝外）"
    return est


print("== 数学层：拓扑 ==")
p = glasses_math.GlassesParams()
v, f = glasses_math.build_glasses(p)
check_mesh("眼镜 默认", v, f, p, glasses_math.count_vertices)
print(f"  默认：{len(v)} 顶点 / {len(f)} 面，全流形、无退化、法线朝外 ✓")

# 形状特征：两个镜框各占一侧、镜腿向后
xs = [c[0] for c in v]
ys = [c[1] for c in v]
assert max(xs) > 0.3 and min(xs) < -0.3, f"两镜框应分居左右：x {min(xs):.2f}..{max(xs):.2f}"
assert min(ys) < -0.5, f"镜腿应向后延伸（−Y）：y 最小 {min(ys):.2f}"
print(f"  形状：两框分居左右（x {min(xs):.2f}..{max(xs):.2f}）、镜腿向后（y 到 {min(ys):.2f}）✓")

print("== 数学层：参数矩阵 ==")
cases = 0
for shape in ('ROUND', 'OVAL', 'SQUARE'):
    for lens in (True, False):
        for lr in (0.12, 0.30):
            for gap in (0.0, 0.20):
                pp = glasses_math.GlassesParams()
                pp.lens_shape = shape
                pp.with_lenses = lens
                pp.lens_radius = lr
                pp.bridge_gap = max(gap, 0.001) * (1.0 if lr > 0.2 else 0.3)
                vv, ff = glasses_math.build_glasses(pp)
                check_mesh(f"眼镜 {shape} lens={lens} r={lr}", vv, ff, pp,
                           glasses_math.count_vertices)
                cases += 1
print(f"  形状 × 镜片 × 半径 × 间距 共 {cases} 组全通过 ✓")

# 镜片开 / 关顶点数不同
p_on = glasses_math.GlassesParams(); p_on.with_lenses = True
p_off = glasses_math.GlassesParams(); p_off.with_lenses = False
assert (glasses_math.count_vertices(p_on) >
        glasses_math.count_vertices(p_off)), "开启镜片应增加顶点"
print("  镜片开关影响顶点数 ✓")

print("== 生成器：算子、实时调参、预设 ==")
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

assert bpy.ops.meshgen.add_glasses() == {'FINISHED'}, "眼镜生成失败"
obj = bpy.context.view_layer.objects.active
settings = obj.meshgen_glasses
assert settings.is_generated
n0 = len(obj.data.vertices)
bm = bmesh.new()
bm.from_mesh(obj.data)
nonman = sum(1 for e in bm.edges if len(e.link_faces) != 2)
bm.free()
assert nonman == 0, f"眼镜有 {nonman} 条非流形边"
print(f"  眼镜：{n0} 顶点，无飞枕形边")

settings.rim_segments = 64
assert settings.rebuild_error == "", settings.rebuild_error
assert len(obj.data.vertices) != n0, "改镜框段数后没重建"
print(f"  实时调参：重建为 {len(obj.data.vertices)} 顶点 ✓")

for key, meta in glasses_presets.PRESETS.items():
    glasses_generator.apply_preset(obj, key)
    assert settings.rebuild_error == "", f"预设 {key} 报错"
    for k, want in meta['params'].items():
        got = getattr(settings, k)
        ok = (isinstance(want, float) and abs(got - want) < 1e-6) or got == want
        assert ok, f"预设 {key} 的 {k} 没生效: {got} != {want}"
print(f"  {len(glasses_presets.PRESETS)} 个预设：全部生效 ✓")
bpy.data.objects.remove(obj, do_unlink=True)

print("== 极端参数不崩 ==")
for kw in (dict(lens_radius=0.02, rim_segments=12),
           dict(lens_radius=1.0, rim_segments=192),
           dict(lens_shape='SQUARE', with_lenses=False, bridge_gap=0.001),
           dict(temple_length=0.0, temple_drop=0.0),
           dict(lens_width=3.0, lens_height=0.2)):
    res = bpy.ops.meshgen.add_glasses(**kw)
    assert res == {'FINISHED'}, f"极端参数 {kw} 失败: {res}"
    o = bpy.context.view_layer.objects.active
    assert len(o.data.vertices) > 0
    bpy.data.objects.remove(o, do_unlink=True)
print("  5 组极端参数：全部生成成功 ✓")

print("== 注销 / 重注册 ==")
mesh_generator.unregister()
mesh_generator.register()
assert hasattr(bpy.types.Object, "meshgen_glasses"), "注销后重注册缺少参数组"
print("  注销后重注册：参数组还在 ✓")

print("GLASSES_SMOKE_OK")
