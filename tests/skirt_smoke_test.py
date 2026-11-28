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


def close(actual, expected, tol=1e-9):
    return abs(actual - expected) <= tol * max(1.0, abs(actual), abs(expected))


def build_with(**kw):
    """按给定的参数生成裙子，返回 (参数对象, 顶点列表)。"""
    p = RuffleParams()
    for k, v in kw.items():
        setattr(p, k, v)
    return p, build_skirt(p)[0]


def check_build(label, **kw):
    p = RuffleParams()
    for k, v in kw.items():
        setattr(p, k, v)
    verts, faces, info = build_skirt(p)

    # 实时重建靠顶点数估算来拦住过高的细分，估算必须与实际生成一致；
    # 状态栏提示里的周期数、小波是否出现、缝线处的张角也要与实际用到的一致
    assert ruffle_math.count_vertices(p) == len(verts), \
        f"[{label}] 顶点数估算 {ruffle_math.count_vertices(p)} != 实际 {len(verts)}"
    wave = ruffle_math.wave_info(p)
    assert (wave['waves_big'], wave['waves_small']) == (info['waves_big'], info['waves_small']), \
        f"[{label}] 周期数估算 {wave} != 实际 {info}"
    assert wave['small_on'] == (int(p.waves_small) > 0 and int(p.levels) >= 2), \
        f"[{label}] 小波是否出现的判断不对: {wave['small_on']}"
    assert close(wave['seam_angle'], info['seam_angle']), \
        f"[{label}] 缝线处张角的估算 {wave['seam_angle']} != 实际 {info['seam_angle']}"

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


def same_points(a, b, tol=1e-12):
    return len(a) == len(b) and all(
        abs(x - u) <= tol and abs(y - v) <= tol and abs(z - w) <= tol
        for (x, y, z), (u, v, w) in zip(a, b))


def frill_rows(p):
    """第一层褶边每一行的 (起始下标, 顶点数, 所属级, v)，以及裙摆环的高度。"""
    n0 = ruffle_math._ring_count(p)
    levels, per = max(1, int(p.levels)), max(1, int(p.rows_per_level))
    base = (1 + (1 if p.waistband_height > 0 else 0) + int(p.body_rows)) * n0
    rows = []
    for k in range(1, levels * per + 1):
        rows.append((base, n0 << ((k - 1) // per + 1), (k - 1) // per + 1, (k / (levels * per)) ** p.row_bias))
        base += n0 << ((k - 1) // per + 1)
    return rows, -(p.waistband_height + p.skirt_length)


def meridian(co, j, n, hem_radius=0.0):
    """顶点在它所在子午面里的位置：(负高度, 沿径向的分量 − hem_radius)。

    两次调用相减时常数项抵消，得到的是位移在 (H, O) 基下的分量。
    """
    th = 2 * math.pi * j / n
    return -co[2], co[0] * math.cos(th) + co[1] * math.sin(th) - hem_radius


def check_seam_follows_body():
    """缝线处的外张角默认继承裙身在裙摆处的张角；取消继承后取手动值。"""
    p = RuffleParams()
    assert ruffle_math.seam_angle(p) == ruffle_math.body_end_angle(p), "默认没有继承裙身在裙摆处的张角"
    p.flare_seam = 80.0                       # 继承时手动值不参与
    assert ruffle_math.seam_angle(p) == ruffle_math.body_end_angle(p), "继承裙身时，手动填的角度不该参与"
    p.seam_follow_body = False
    assert close(ruffle_math.seam_angle(p), math.radians(80.0))

    # 直筒 A 字裙：最后一段的张角就是整条裙身的张角；下摆越向外张开，裙摆处越平
    p = RuffleParams()
    assert close(ruffle_math.body_end_angle(p),
                 math.atan2(p.hem_radius - p.waist_radius, p.skirt_length))
    flared = RuffleParams()
    flared.flare_power = 2.0
    assert ruffle_math.body_end_angle(flared) > ruffle_math.body_end_angle(p)

    # 几何上：关掉波浪后，“继承”生成的褶边与“手动填成裙身张角”的一模一样，
    # 与填成别的角度的不同
    calm = dict(amp_big=0.0, waves_small=0)
    body_angle = math.degrees(ruffle_math.body_end_angle(RuffleParams()))
    p, inherit = build_with(**calm)
    _, manual = build_with(seam_follow_body=False, flare_seam=body_angle, **calm)
    _, other = build_with(seam_follow_body=False, flare_seam=80.0, **calm)
    assert same_points(inherit, manual), "继承裙身时，褶边没有用裙摆在裙摆处的张角"
    assert not same_points(inherit, other, 1e-6), "手动填的缝线角度没有生效"

    # 裙身自己变，缝线处的张角跟着变：把裙摆收窄成倒锥，褶边在缝线处应当向内收
    p, narrow = build_with(hem_radius=0.3, **calm)
    assert ruffle_math.body_end_angle(p) < 0.0, "裙摆比腰细时裙身在裙摆处的张角应为负（向内）"
    rows, _hem_z = frill_rows(p)
    base, n, _level, v = rows[0]
    outside = [j for j in range(n) if meridian(narrow[base + j], j, n, p.hem_radius)[1] >= 0.0]
    assert not outside, f"裙身向内收时，褶边第一行应当落在裙摆环的内侧，这些顶点却在外侧: {outside[:5]}"
    # 对照：裙摆向外张开时第一行在外侧
    p, wide = build_with(**calm)
    rows, _hem_z = frill_rows(p)
    base, n, _level, v = rows[0]
    inside = [j for j in range(n) if meridian(wide[base + j], j, n, p.hem_radius)[1] <= 0.0]
    assert not inside, f"裙身向外张开时，褶边第一行应当落在裙摆环的外侧，这些顶点却在内侧: {inside[:5]}"
    print("  缝线处继承裙身张角 OK")


def check_small_wave():
    """小波只落在第二次细分之后的环上，沿坡向偏移；大波沿法向偏移。两个方向互相垂直。"""
    calm_small = dict(amp_big=0.0, amp_small=0.3)       # 关掉大波，单独看小波
    n0 = ruffle_math._ring_count(RuffleParams())
    for levels in (2, 3):
        p, with_small = build_with(levels=levels, **calm_small)
        q, without = build_with(levels=levels, waves_small=0, **calm_small)
        assert ruffle_math.wave_info(p)['small_on'] is True
        rows, _hem_z = frill_rows(p)
        beta0, beta1 = ruffle_math.seam_angle(p), math.radians(p.flare_edge)
        per = int(p.rows_per_level)
        v_small = (per / (levels * per)) ** p.row_bias
        touched = 0
        for base, n, level, v in rows:
            cb, sb = math.cos(beta0 + (beta1 - beta0) * v), math.sin(beta0 + (beta1 - beta0) * v)
            moves = []
            for j in range(n):
                d_h, d_o = meridian(with_small[base + j], j, n)
                e_h, e_o = meridian(without[base + j], j, n)
                moves.append((d_h - e_h, d_o - e_o))
            if level == 1:
                assert all(abs(a) < 1e-12 and abs(b) < 1e-12 for a, b in moves), \
                    f"细分级数 {levels}：第 1 级的某一行的 {len(moves)} 个顶点里有受小波影响的"
                continue
            touched += n
            for d_h, d_o in moves:
                # N̂ = cb·O − sb·H 是大波的方向；D̂ = cb·H + sb·O 是小波的方向，二者垂直
                normal, slope = cb * d_o - sb * d_h, cb * d_h + sb * d_o
                assert abs(normal) <= 1e-9 * max(1.0, abs(slope)), \
                    f"细分级数 {levels}：小波的位移没有落在坡向上（法向分量 {normal}）"
            ramp = (v - v_small) / (1.0 - v_small)
            assert close(max(abs(cb * d_h + sb * d_o) for d_h, d_o in moves), p.amp_small * ramp, 1e-9), \
                f"细分级数 {levels}：第 {level} 级 v={v:.3f} 处小波的幅度不对"
        assert touched == per * n0 * sum(2 ** lvl for lvl in range(2, levels + 1)), "受小波影响的顶点数不对"

    # 细分级数为 1：没有第二次细分，小波完全不出现
    p, single = build_with(levels=1, **calm_small)
    _, plain = build_with(levels=1, waves_small=0, **calm_small)
    assert ruffle_math.wave_info(p)['small_on'] is False and same_points(single, plain), \
        "细分级数为 1 时不该出现小波"

    # 大波只沿法向偏移，坡向分量为 0
    p, with_big = build_with(amp_big=0.3, amp_small=0.0)
    _, calm = build_with(amp_big=0.0, amp_small=0.0)
    big = _Wave(p.waves_big, p.phase_big, 0.0, None)
    rows, _hem_z = frill_rows(p)
    beta0, beta1 = ruffle_math.seam_angle(p), math.radians(p.flare_edge)
    for base, n, _level, v in rows:
        cb, sb = math.cos(beta0 + (beta1 - beta0) * v), math.sin(beta0 + (beta1 - beta0) * v)
        for j in range(n):
            d_h, d_o = meridian(with_big[base + j], j, n)
            e_h, e_o = meridian(calm[base + j], j, n)
            d_h, d_o = d_h - e_h, d_o - e_o
            assert abs(cb * d_h + sb * d_o) <= 1e-9 * max(1.0, abs(d_h), abs(d_o)), "大波的位移没有落在法向上"
            assert close(cb * d_o - sb * d_h, p.amp_big * v ** p.big_power * big.value(j / n), 1e-9), \
                "大波的幅度不对"
    print("  小波只在第二次细分之后、沿坡向；大波沿法向 OK")


def zero_crossings(values, eps=1e-9):
    """一圈数值里符号变化的次数（首尾相接）。近似为 0 的采样点跳过。"""
    signs = [1 if v > eps else -1 for v in values if abs(v) > eps]
    return sum(1 for a, b in zip(signs, signs[1:] + signs[:1]) if a != b)


def check_wave_counts():
    """周期数取任意整数都有效，只有上限；上限是所在循环边点数的一半，随基础段数变。"""
    assert ruffle_math.wave_limits(48, TRANSITION_TRI) == (48, 96)
    assert ruffle_math.wave_limits(25, TRANSITION_TRI) == (25, 50)
    assert ruffle_math.wave_limits(25, TRANSITION_QUAD) == (26, 52), "全四边过渡带会把奇数段数补成偶数"
    assert ruffle_math.wave_limits(3, TRANSITION_TRI) == (8, 16), "基础段数不足 8 时按 8 计"

    p = RuffleParams()
    p.base_segments, p.waves_big, p.waves_small = 12, 999, 999
    assert ruffle_math.effective_waves(p) == (12, 24) and (p.waves_big, p.waves_small) == (999, 999), \
        "effective_waves 应当只看不改"
    assert ruffle_math.clamp_waves(p) is True and (p.waves_big, p.waves_small) == (12, 24)
    assert ruffle_math.clamp_waves(p) is False, "已在范围内时不应再改动"
    p.waves_big, p.waves_small = 7, 0
    assert ruffle_math.clamp_waves(p) is False and (p.waves_big, p.waves_small) == (7, 0)
    p.waves_big = 0
    assert ruffle_math.clamp_waves(p) is True and p.waves_big == 1, "大周期数至少为 1"

    # 不是约数的周期数也要正好生成那么多圈波：在自由边上一圈数位移的过零次数，应是周期数的两倍
    for base, big_n, small_n in ((24, 23, 47), (24, 7, 13), (12, 12, 24), (30, 29, 0)):
        p, with_big = build_with(base_segments=base, waves_big=big_n, amp_big=0.3, amp_small=0.0)
        _, calm = build_with(base_segments=base, amp_big=0.0, amp_small=0.0)
        index, n, _level, v = frill_rows(p)[0][-1]
        beta = ruffle_math.seam_angle(p) + (math.radians(p.flare_edge) - ruffle_math.seam_angle(p)) * v
        cb, sb = math.cos(beta), math.sin(beta)
        normal = []
        for j in range(n):
            d_h, d_o = meridian(with_big[index + j], j, n)
            e_h, e_o = meridian(calm[index + j], j, n)
            normal.append(cb * (d_o - e_o) - sb * (d_h - e_h))
        assert zero_crossings(normal) == 2 * big_n, \
            f"大周期 {big_n}（基础段数 {base}）在自由边上实际的波数不对: {zero_crossings(normal) / 2}"
        if not small_n:
            continue
        q, with_small = build_with(base_segments=base, waves_big=big_n, amp_big=0.3,
                                   waves_small=small_n, amp_small=0.2)
        slope = []
        for j in range(n):
            d_h, d_o = meridian(with_small[index + j], j, n)
            e_h, e_o = meridian(with_big[index + j], j, n)
            slope.append(cb * (d_h - e_h) + sb * (d_o - e_o))
        assert zero_crossings(slope) == 2 * small_n, \
            f"小周期 {small_n}（基础段数 {base}）在自由边上实际的波数不对: {zero_crossings(slope) / 2}"
    print("  周期数：任意整数都有效，上限随基础段数变 OK")


def main():
    print("== 数学层 ==")
    check_seam_follows_body()
    check_small_wave()
    check_wave_counts()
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
    v, f, info = check_build("any-count", base_segments=12, waves_big=5, waves_small=7)
    assert (info['waves_big'], info['waves_small']) == (5, 7), f"不是约数的周期数没有生效: {info}"
    v, f, info = check_build("over-limit", base_segments=12, waves_big=30, waves_small=50)
    assert (info['waves_big'], info['waves_small']) == (12, 24), f"超过上限的周期数应按上限计: {info}"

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
