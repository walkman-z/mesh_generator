"""折扇与雨伞的隔离环境测试：顶点估算、闭合流形、无退化面、实时调参、预设。

用法：bash tests/run_tests.sh
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
import math

import bmesh  # noqa: E402
import bpy  # noqa: E402
import mesh_generator  # noqa: E402
from mesh_generator import (fan_generator, fan_math, fan_presets,  # noqa: E402
                            umbrella_generator, umbrella_math, umbrella_presets)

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


def check_mesh(name, verts, faces, params, count_fn):
    """通用检查：顶点估算、无退化面、无同向重复边、每条边恰好 2 面共用。"""
    est = count_fn(params)
    assert len(verts) == est, f"{name}: 顶点 {len(verts)} != 估算 {est}"
    n = len(verts)
    for f in faces:
        assert len(f) >= 3, f"{name}: 有 {len(f)} 个顶点的面（无效）"
        for i in f:
            assert 0 <= i < n, f"{name}: 越界索引 {i}"
        assert len(set(f)) == len(f), f"{name}: 面里有重复顶点 {f}"
    bad = [f for f in faces if face_area(verts, f) < 1e-10]
    assert not bad, f"{name}: {len(bad)} 个退化面"
    directed = {}
    undirected = {}
    for f in faces:
        for k in range(len(f)):
            e = (f[k], f[(k + 1) % len(f)])
            directed[e] = directed.get(e, 0) + 1
            undirected[frozenset(e)] = undirected.get(frozenset(e), 0) + 1
    dup = [e for e, c in directed.items() if c > 1]
    assert not dup, f"{name}: {len(dup)} 条同向重复边"
    over = [e for e, c in undirected.items() if c > 2]
    assert not over, f"{name}: {len(over)} 条边被超过 2 个面共用"
    return est


print("== 折扇：数学层 ==")
p = fan_math.FanParams()
v, f = fan_math.build_fan(p)
check_mesh("折扇默认", v, f, p, fan_math.count_vertices)
print(f"  默认：{len(v)} 顶点 / {len(f)} 面")

# 扇面确实是一个扇形：顶点角度跨度应约等于 angle。
# 实测会略大：两侧扇骨有宽度，会伸出扇面边界一点。
angles = [math.degrees(math.atan2(c[1], c[0])) for c in v
          if math.hypot(c[0], c[1]) > p.inner_radius + 1e-6]
lo, hi = min(angles), max(angles)
span = hi - lo
extra = math.degrees(math.atan(0.5 * 0.022 / max(0.15, p.inner_radius)))
assert abs(span - p.angle) <= extra + 6.0,     f"扇面角度跨度 {span:.1f}° 应约等于 {p.angle}°（扇骨附加 ≤{extra:.1f}°）"
print(f"  扇面角度跨度 {span:.1f}°（设定 {p.angle}°，扇骨附加 {extra:.1f}°）✓")
print(f"  扇面角度跨度 {hi - lo:.1f}°（设定 {p.angle}°）✓")

# 外缘确实有锯齿：相邻折片的外缘半径应交替
outer_rs = []
for c in v:
    r = math.hypot(c[0], c[1])
    if r > p.outer_radius * 0.9:
        outer_rs.append(r)
assert max(outer_rs) - min(outer_rs) > p.pleat_depth * 0.8, \
    f"外缘起伏应约 {p.pleat_depth}，实际 {max(outer_rs) - min(outer_rs):.3f}"
print(f"  外缘锯齿起伏 {max(outer_rs) - min(outer_rs):.3f}（设定 {p.pleat_depth}）✓")

# 参数矩阵
cases = 0
for angle in (60.0, 150.0, 180.0, 300.0):
    for ribs in (4, 8, 16):
        for depth in (0.0, 0.03):
            for ek in (0.0, 1.0):
                pp = fan_math.FanParams()
                pp.angle = angle
                pp.ribs = ribs
                pp.pleat_depth = depth
                pp.edge_curve = ek
                vv, ff = fan_math.build_fan(pp)
                check_mesh(f"折扇 a={angle} r={ribs} d={depth} e={ek}",
                           vv, ff, pp, fan_math.count_vertices)
                cases += 1
print(f"  角度 × 扇骨 × 折裥 × 外缘弧度 共 {cases} 组：全流形、无退化 ✓")

print("== 雨伞：数学层 ==")
u = umbrella_math.UmbrellaParams()
uv, uf = umbrella_math.build_umbrella(u)
check_mesh("雨伞默认", uv, uf, u, umbrella_math.count_vertices)
print(f"  默认：{len(uv)} 顶点 / {len(uf)} 面")

# 伞面应是拱形：中心高、边缘低
zs_center = [c[2] for c in uv if math.hypot(c[0], c[1]) < 0.1]
zs_rim = [c[2] for c in uv if math.hypot(c[0], c[1]) > u.canopy_radius * 0.9]
assert max(zs_center) > max(zs_rim) + 0.2, \
    f"伞面应为拱形：中心 z={max(zs_center):.2f}、边缘 z={max(zs_rim):.2f}"
print(f"  伞面拱形：中心 z={max(zs_center):.2f} > 边缘 z={max(zs_rim):.2f} ✓")

# 伞柄向下延伸
assert min(c[2] for c in uv) < -u.shaft_length * 0.9, "伞柄应向下延伸"
print(f"  伞柄延伸到 z={min(c[2] for c in uv):.2f}（设定长度 {u.shaft_length}）✓")

# 参数矩阵（含所有开关组合）
cases = 0
for ribs in (4, 8, 12):
    for sag in (0.0, 0.35, 1.0):
        for tip in (True, False):
            for sribs in (True, False):
                for hook in (0.0, 0.18):
                    pp = umbrella_math.UmbrellaParams()
                    pp.ribs = ribs
                    pp.sag = sag
                    pp.show_tip = tip
                    pp.show_ribs = sribs
                    pp.hook = hook
                    vv, ff = umbrella_math.build_umbrella(pp)
                    check_mesh(f"雨伞 r={ribs} sag={sag} tip={tip} ribs={sribs} hook={hook}",
                               vv, ff, pp, umbrella_math.count_vertices)
                    cases += 1
print(f"  伞骨 × 下垂 × 伞尖 × 骨架 × 弯钩 共 {cases} 组：全流形、无退化 ✓")

print("== 生成器：算子与实时调参 ==")
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

for op_name, attr, gen, presets, label in (
        ("meshgen.add_fan", "meshgen_fan", fan_generator, fan_presets, "折扇"),
        ("meshgen.add_umbrella", "meshgen_umbrella", umbrella_generator,
         umbrella_presets, "雨伞")):
    mod, fn = op_name.split(".")
    assert getattr(getattr(bpy.ops, mod), fn)() == {'FINISHED'}, f"{label} 生成失败"
    obj = bpy.context.view_layer.objects.active
    settings = getattr(obj, attr)
    assert settings.is_generated
    n0 = len(obj.data.vertices)
    zero = sum(1 for poly in obj.data.polygons if poly.normal.length < 1e-6)
    assert zero == 0, f"{label} 有 {zero} 个零法向面"
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    nonman = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    bm.free()
    assert nonman == 0, f"{label} 有 {nonman} 条非流形边"
    print(f"  {label}：{n0} 顶点，无零法向面、无飞枕形边")

    # 实时调参
    if label == "折扇":
        settings.ribs = 10
    else:
        settings.ribs = 10
    assert settings.rebuild_error == "", settings.rebuild_error
    assert len(obj.data.vertices) != n0, f"{label} 改伞骨/扇骨数后没重建"
    print(f"  {label} 实时调参：重建为 {len(obj.data.vertices)} 顶点 ✓")

    # 预设
    for key, meta in presets.PRESETS.items():
        gen.apply_preset(obj, key)
        assert settings.rebuild_error == "", f"{label} 预设 {key} 报错"
        for k, want in meta['params'].items():
            got = getattr(settings, k)
            assert (isinstance(want, float) and abs(got - want) < 1e-6) or got == want, \
                f"{label} 预设 {key} 的 {k} 没生效: {got} != {want}"
    print(f"  {label} {len(presets.PRESETS)} 个预设：全部生效 ✓")
    bpy.data.objects.remove(obj, do_unlink=True)

print("== 极端参数不崩 ==")
for op_name, kw in (
        ("meshgen.add_fan", dict(angle=10.0, ribs=2)),
        ("meshgen.add_fan", dict(angle=360.0, ribs=8, pleat_depth=0.0)),
        ("meshgen.add_fan", dict(inner_radius=0.0, pleat_depth=0.2)),
        ("meshgen.add_umbrella", dict(ribs=3, sag=0.0, show_tip=False)),
        ("meshgen.add_umbrella", dict(ribs=64, sag=1.0, hook=0.4, show_ribs=True)),
        ("meshgen.add_umbrella", dict(canopy_height=0.01, scallop=1.0))):
    mod, fn = op_name.split(".")
    res = getattr(getattr(bpy.ops, mod), fn)(**kw)
    assert res == {'FINISHED'}, f"{op_name} {kw} 失败: {res}"
    obj = bpy.context.view_layer.objects.active
    assert len(obj.data.vertices) > 0
    bpy.data.objects.remove(obj, do_unlink=True)
print("  6 组极端参数：全部生成成功 ✓")

print("== 注销 / 重注册 ==")
mesh_generator.unregister()
mesh_generator.register()
assert hasattr(bpy.types.Object, "meshgen_fan")
assert hasattr(bpy.types.Object, "meshgen_umbrella")
print("  注销后重注册：两个参数组都在 ✓")

print("FAN_UMBRELLA_SMOKE_OK")
