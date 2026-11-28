"""褶边裙子的隔离环境冒烟测试：拓扑、朝向、参数变体、算子与预设。

用法（Git Bash，仓库根目录，先按 AGENTS.md 设置 BLENDER_USER_* 隔离变量）：
  blender --background --factory-startup --python tests/skirt_smoke_test.py
"""

import math
import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)

import bpy  # noqa: E402

import mesh_generator  # noqa: E402
from mesh_generator import ruffle_math, skirt_presets  # noqa: E402
from mesh_generator.ruffle_math import (  # noqa: E402
    RuffleParams, build_skirt, _Wave, TRANSITION_TRI, TRANSITION_QUAD)


def expected_counts(p):
    """按结构公式独立推算顶点数与面数。"""
    n0 = max(8, int(p.base_segments))
    if p.transition == TRANSITION_QUAD and n0 % 2:
        n0 += 1
    rings = 1 + (1 if p.waistband_height > 0 else 0) + int(p.body_rows)
    verts = rings * n0
    faces = (rings - 1) * n0
    last = n0
    for tier in range(min(2, max(1, int(p.tiers)))):
        if tier == 1:
            verts += n0
        prev = n0
        for k in range(1, int(p.levels) * int(p.rows_per_level) + 1):
            n = n0 << ((k - 1) // int(p.rows_per_level) + 1)
            verts += n
            if n == prev:
                faces += n
            else:
                faces += prev * 3 // 2 if p.transition == TRANSITION_QUAD else prev * 2
            prev = n
        last = prev
    boundary = n0 + last + (n0 + last if int(p.tiers) >= 2 else 0)
    return verts, faces, boundary, rings * n0, n0


def edge_report(faces):
    """返回 (同向重复边数, 边界边数)。同向重复说明相邻面朝向不一致。"""
    directed = {}
    for f in faces:
        for k in range(len(f)):
            e = (f[k], f[(k + 1) % len(f)])
            directed[e] = directed.get(e, 0) + 1
    dup = sum(1 for c in directed.values() if c > 1)
    boundary = sum(1 for (a, b), c in directed.items() if c == 1 and (b, a) not in directed)
    return dup, boundary


def face_normal(verts, f):
    """Newell 法法向。"""
    nx = ny = nz = 0.0
    for k in range(len(f)):
        x0, y0, z0 = verts[f[k]]
        x1, y1, z1 = verts[f[(k + 1) % len(f)]]
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    return nx, ny, nz


def check_build(label, **kw):
    p = RuffleParams()
    for k, v in kw.items():
        setattr(p, k, v)
    verts, faces, info = build_skirt(p)

    # 实时重建靠顶点数估算来拦住过高的细分，估算必须与实际生成一致；
    # 状态栏提示里的周期数也要与实际用到的一致
    assert ruffle_math.count_vertices(p) == len(verts), \
        f"[{label}] 顶点数估算 {ruffle_math.count_vertices(p)} != 实际 {len(verts)}"
    assert ruffle_math.wave_info(p) == {'waves_big': info['waves_big'], 'waves_small': info['waves_small']}, \
        f"[{label}] 周期数估算 {ruffle_math.wave_info(p)} != 实际 {info}"

    ev, ef, eb, body_verts, n0 = expected_counts(p)
    assert len(verts) == ev, f"[{label}] 顶点数 {len(verts)} != 期望 {ev}"
    assert len(faces) == ef, f"[{label}] 面数 {len(faces)} != 期望 {ef}"

    for x, y, z in verts:
        assert x == x and y == y and z == z, f"[{label}] 含 NaN"

    dup, boundary = edge_report(faces)
    assert dup == 0, f"[{label}] 存在 {dup} 条同向重复边（朝向不一致或非流形）"
    assert boundary == eb, f"[{label}] 边界边 {boundary} != 期望 {eb}"

    # 裙身法线朝外
    body_faces = faces[:(body_verts // n0 - 1) * n0]
    for f in body_faces:
        nx, ny, nz = face_normal(verts, f)
        cx = sum(verts[i][0] for i in f)
        cy = sum(verts[i][1] for i in f)
        assert nx * cx + ny * cy > 0.0, f"[{label}] 裙身面 {f} 法线未朝外"

    # 褶边各环顶点数逐级翻倍：从缝线环之后按顺序切块
    base = body_verts
    prev = n0
    for k in range(1, int(p.levels) * int(p.rows_per_level) + 1):
        n = n0 << ((k - 1) // int(p.rows_per_level) + 1)
        base += n
        prev = n

    print(f"  [{label}] OK verts={len(verts)} faces={len(faces)} boundary={boundary} "
          f"waves={info['waves_big']}/{info['waves_small'] or '无'}")
    return verts, faces, info


def run_operator(label, kw):
    before = set(bpy.data.objects.keys())
    res = bpy.ops.meshgen.add_ruffle_skirt(**kw)
    assert res == {'FINISHED'}, f"[{label}] 算子未成功: {res}"
    names = [n for n in bpy.data.objects.keys() if n not in before]
    assert len(names) == 1, f"[{label}] 应只生成 1 个对象"
    mesh = bpy.data.objects[names[0]].data
    p = RuffleParams()
    for k, v in kw.items():
        setattr(p, k, v)
    ev, ef, _eb, _bv, _n0 = expected_counts(p)
    assert len(mesh.vertices) == ev, f"[{label}] 算子顶点数 {len(mesh.vertices)} != {ev}"
    assert len(mesh.polygons) == ef, f"[{label}] 算子面数 {len(mesh.polygons)} != {ef}"
    assert not mesh.validate(verbose=False), f"[{label}] mesh.validate() 报告非法数据"
    area = sum(poly.area for poly in mesh.polygons)
    assert area > 1e-6, f"[{label}] 面积异常"
    print(f"  [{label}] OK verts={len(mesh.vertices)} faces={len(mesh.polygons)} area={area:.3f}")


def main():
    print("== 数学层 ==")
    check_build("default")
    check_build("quad-transition", transition=TRANSITION_QUAD)
    check_build("two-tiers", tiers=2)
    check_build("two-tiers-quad", tiers=2, transition=TRANSITION_QUAD)
    check_build("three-levels", levels=3)
    check_build("one-row-per-level", rows_per_level=1)
    check_build("no-waistband", waistband_height=0.0)
    check_build("jitter", jitter=0.5, seed=7)
    check_build("no-small-wave", waves_small=0)
    check_build("odd-segments-quad", base_segments=25, transition=TRANSITION_QUAD)
    v, f, info = check_build("snap-waves", base_segments=12, waves_big=5, waves_small=0)
    assert info['waves_big'] == 4, f"周期数未吸附到约数: {info['waves_big']}"

    print("== 周期采样 ==")
    w = _Wave(48, 0.0, 96, 0.0, None)
    nyq = [w.value(j / 96) for j in range(4)]
    assert all(abs(a - b) < 1e-9 for a, b in zip(nyq, [1, -1, 1, -1])), f"隔点交错采样异常: {nyq}"
    fine = [w.value(j / 192) for j in range(4)]
    assert all(abs(a - b) < 1e-9 for a, b in zip(fine, [1, 0, -1, 0])), f"细分后采样异常: {fine}"
    # 96 个顶点采 48 个波 = 隔点交错，刚好是下限；48 个顶点每波只有 1 点，采不出来
    assert w.gain(96) == 1.0 and w.gain(192) == 1.0, "能采样的环增益应为 1"
    assert w.gain(48) == 0.0, "每波不足 2 个顶点时增益应为 0"
    w2 = _Wave(40, 0.0, 96, 0.0, None)   # 40 吸附到 32
    assert w2.count == 32, f"40 应吸附为 32，得到 {w2.count}"
    print("  采样与吸附 OK")

    print("== 算子 ==")
    mesh_generator.register()
    assert hasattr(bpy.types, "MESHGEN_OT_add_ruffle_skirt"), "算子类未注册"
    run_operator("default", {})
    run_operator("quad", {"transition": TRANSITION_QUAD})
    run_operator("double", {"tiers": 2})

    print("== 预设 ==")
    for key, meta in skirt_presets.PRESETS.items():
        run_operator(f"preset-{key}", dict(meta['params']))

    print("== 注销 / 重注册 ==")
    mesh_generator.unregister()
    mesh_generator.register()
    assert bpy.ops.meshgen.add_ruffle_skirt() == {'FINISHED'}
    assert bpy.ops.meshgen.add_shell() == {'FINISHED'}, "海螺算子被影响"
    print("  重注册后两个算子均正常")

    print("SKIRT_SMOKE_OK")


try:
    main()
except AssertionError as e:
    print(f"SKIRT_SMOKE_FAIL: {e}")
    sys.exit(1)
except Exception as e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    print(f"SKIRT_SMOKE_FAIL: {e}")
    sys.exit(1)
