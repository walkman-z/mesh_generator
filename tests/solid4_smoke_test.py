"""齿轮 / 螺栓 / 螺母 / 纽扣的隔离环境测试：拓扑、顶点估算、实时调参、预设、极值。

用法：bash tests/run_tests.sh
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
import math

import bmesh  # noqa: E402
import bpy  # noqa: E402
import mesh_generator  # noqa: E402
from mesh_generator import (bolt_generator, bolt_math, bolt_presets,  # noqa: E402
                            button_generator, button_math, button_presets,
                            gear_generator, gear_math, gear_presets,
                            nut_generator, nut_math, nut_presets)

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
    """通用检查：顶点估算、无退化面、无同向重复边、每条边恰好 2 面共用、体积为正。"""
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


GENS = (
    ("齿轮", gear_math, gear_generator, gear_presets, gear_math.GearParams),
    ("螺栓", bolt_math, bolt_generator, bolt_presets, bolt_math.BoltParams),
    ("螺母", nut_math, nut_generator, nut_presets, nut_math.NutParams),
    ("纽扣", button_math, button_generator, button_presets, button_math.ButtonParams),
)

print("== 数学层：拓扑 ==")
for label, mathmod, _gen, _pre, params_cls in GENS:
    p = params_cls()
    modname = mathmod.__name__.split('.')[-1]
    build = getattr(mathmod, "build_" + modname.split('_')[0])
    count = mathmod.count_vertices
    v, f = build(p)
    check_mesh(f"{label} 默认", v, f, p, count)
    print(f"  {label}：{len(v)} 顶点 / {len(f)} 面，全流形、无退化、法线朝外 ✓")

print("== 数学层：参数矩阵 ==")
# 齿轮
cases = 0
for teeth in (8, 20, 60):
    for module in (0.02, 0.06):
        for bore in (0.0, 0.10):
            pp = gear_math.GearParams()
            pp.teeth = teeth
            pp.module = module
            pp.bore_radius = bore
            vv, ff = gear_math.build_gear(pp)
            check_mesh(f"齿轮 t={teeth} m={module} b={bore}",
                       vv, ff, pp, gear_math.count_vertices)
            cases += 1
print(f"  齿轮：齿数×模数×轴孔 共 {cases} 组全通过 ✓")

cases = 0
for rows in (4, 12, 32):
    for seg in (8, 16, 32):
        for tlen in (0.0, 0.5, 1.0):
            for depth in (0.0, 0.01):
                pp = bolt_math.BoltParams()
                pp.shaft_rows = rows
                pp.segments = seg
                pp.thread_length = tlen
                pp.thread_depth = depth
                vv, ff = bolt_math.build_bolt(pp)
                check_mesh(f"螺栓 r={rows} s={seg} t={tlen} d={depth}",
                           vv, ff, pp, bolt_math.count_vertices)
                cases += 1
print(f"  螺栓：行数×段数×螺纹长×牙深 共 {cases} 组全通过 ✓")

cases = 0
for af in (0.1, 0.28, 0.6):
    for th in (0.03, 0.12):
        for ch in (0.0, 0.16):
            for bch in (0.0, 0.22):
                pp = nut_math.NutParams()
                pp.across_flats = af
                pp.thickness = th
                pp.chamfer = ch
                pp.bore_chamfer = bch
                pp.bore_radius = min(0.1, af * 0.3)
                vv, ff = nut_math.build_nut(pp)
                check_mesh(f"螺母 af={af} th={th} ch={ch} bch={bch}",
                           vv, ff, pp, nut_math.count_vertices)
                cases += 1
print(f"  螺母：对边×厚度×外倒角×孔倒角 共 {cases} 组全通过 ✓")

cases = 0
for holes in ('NONE', 'TWO', 'FOUR'):
    for disp in (0.0, 0.45):
        for ed in (0.0, 0.55, 1.0):
            pp = button_math.ButtonParams()
            pp.holes = holes
            pp.dish_depth = disp
            pp.edge_round = ed
            vv, ff = button_math.build_button(pp)
            check_mesh(f"纽扣 {holes} dish={disp} edge={ed}",
                       vv, ff, pp, button_math.count_vertices)
            cases += 1
print(f"  纽扣：孔数×凹陷×圆角 共 {cases} 组全通过 ✓")

print("== 生成器：算子、实时调参、预设 ==")
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

for label, mathmod, gen, pres, params_cls in GENS:
    opname = "meshgen.add_" + mathmod.__name__.split('.')[-1].split('_')[0]
    attr = gen.SETTINGS
    mod, fn = opname.split(".")
    assert getattr(getattr(bpy.ops, mod), fn)() == {'FINISHED'}, f"{label} 生成失败"
    obj = bpy.context.view_layer.objects.active
    settings = getattr(obj, attr)
    assert settings.is_generated
    n0 = len(obj.data.vertices)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    nonman = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    bm.free()
    assert nonman == 0, f"{label} 有 {nonman} 条非流形边"
    print(f"  {label}：{n0} 顶点，无飞枕形边")

    # 实时调参：改一个必然改变顶点数的参数
    if label == "齿轮":
        settings.teeth = 30
    elif label == "螺栓":
        settings.shaft_rows = 48
    elif label == "螺母":
        settings.segments = 32
    else:
        settings.segments = 96
    assert settings.rebuild_error == "", settings.rebuild_error
    assert len(obj.data.vertices) != n0, f"{label} 改参数后没重建"
    print(f"  {label} 实时调参：重建为 {len(obj.data.vertices)} 顶点 ✓")

    for key, meta in pres.PRESETS.items():
        gen.apply_preset(obj, key)
        assert settings.rebuild_error == "", f"{label} 预设 {key} 报错"
        for k, want in meta['params'].items():
            got = getattr(settings, k)
            ok = (isinstance(want, float) and abs(got - want) < 1e-6) or got == want
            assert ok, f"{label} 预设 {key} 的 {k} 没生效: {got} != {want}"
    print(f"  {label} {len(pres.PRESETS)} 个预设：全部生效 ✓")
    bpy.data.objects.remove(obj, do_unlink=True)

print("== 极端参数不崩 ==")
for opname, kw in (
        ("meshgen.add_gear", dict(teeth=3, module=0.02, bore_radius=0.0)),
        ("meshgen.add_gear", dict(teeth=200, module=0.01)),
        ("meshgen.add_bolt", dict(shaft_rows=3, segments=6)),
        ("meshgen.add_bolt", dict(thread_depth=0.0, tip_chamfer=0.0)),
        ("meshgen.add_nut", dict(chamfer=0.0, bore_chamfer=0.0)),
        ("meshgen.add_button", dict(holes='NONE', dish_depth=0.0, edge_round=0.0)),
        ("meshgen.add_button", dict(holes='TWO', hole_spacing=0.0))):
    mod, fn = opname.split(".")
    res = getattr(getattr(bpy.ops, mod), fn)(**kw)
    assert res == {'FINISHED'}, f"{opname} {kw} 失败: {res}"
    obj = bpy.context.view_layer.objects.active
    assert len(obj.data.vertices) > 0
    bpy.data.objects.remove(obj, do_unlink=True)
print("  7 组极端参数：全部生成成功 ✓")

print("== 注销 / 重注册 ==")
mesh_generator.unregister()
mesh_generator.register()
for attr in ("meshgen_gear", "meshgen_bolt", "meshgen_nut", "meshgen_button"):
    assert hasattr(bpy.types.Object, attr), f"注销后重注册缺少 {attr}"
print("  注销后重注册：四个参数组都在 ✓")

print("SOLID4_SMOKE_OK")
