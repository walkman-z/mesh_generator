"""海螺的隔离环境冒烟测试：注册插件、执行算子、校验拓扑、朝向与自动贴合。

用法（Git Bash，仓库根目录）：
  bash tests/run_tests.sh
"""

import copy
import math
import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)

import bpy  # noqa: E402

import mesh_generator  # noqa: E402
from mesh_generator import presets, shell_generator, shell_math  # noqa: E402
from mesh_generator.shell_math import ShellParams, TIP_TURNS  # noqa: E402

DEFAULTS = dict(
    a=1.0, growth=1.30, n_turns=6.5, pitch=0.0, whorl_ratio=0.0, whorl_overlap=0.18,
    shape='ELLIPSE', ellipse_ratio=2.2,
    aperture_pinch=0.25, tilt_deg=10.0, twist_deg=0.0,
    profile='RIBBED', rib_amplitude=0.04, rib_count=10,
    cap_aperture=False, segments_per_turn=64, ring_segments=32, scale=1.0,
)


def expected_counts(kw):
    """按结构公式推算期望的顶点数与面数。

    尖端在设定圈数之外多绕 TIP_TURNS 圈，所以环数按 (圈数 + TIP_TURNS) 算。
    """
    n_theta = max(8, int(math.ceil((kw['n_turns'] + TIP_TURNS) * kw['segments_per_turn'])))
    n_t = max(8, kw['ring_segments'])
    verts = 1 + (n_theta + 1) * n_t + (1 if kw['cap_aperture'] else 0)
    faces = n_t * (1 + n_theta) + (n_t if kw['cap_aperture'] else 0)
    return verts, faces


def signed_volume(mesh):
    """散度定理求有向体积：法线朝外时为正。"""
    total = 0.0
    for poly in mesh.polygons:
        total += poly.center.dot(poly.normal) * poly.area
    return total / 3.0


def run_variant(kw, label):
    full = copy.deepcopy(DEFAULTS)
    full.update(kw)
    before = set(bpy.data.objects.keys())
    res = bpy.ops.meshgen.add_shell(**kw)
    assert res == {'FINISHED'}, f"[{label}] 算子未成功: {res}"
    new_names = [n for n in bpy.data.objects.keys() if n not in before]
    assert len(new_names) == 1, f"[{label}] 应只生成 1 个对象, 得到 {new_names}"
    mesh = bpy.data.objects[new_names[0]].data

    ev, ef = expected_counts(full)
    assert len(mesh.vertices) == ev, \
        f"[{label}] 顶点数 {len(mesh.vertices)} != 期望 {ev}"
    assert len(mesh.polygons) == ef, \
        f"[{label}] 面数 {len(mesh.polygons)} != 期望 {ef}"

    # 实时重建靠顶点数估算来拦住过高的细分，估算必须与实际生成一致
    params = ShellParams()
    for name, value in full.items():
        setattr(params, name, value)
    assert shell_generator.count_vertices(params) == ev, \
        f"[{label}] 顶点数估算 {shell_generator.count_vertices(params)} != 实际 {ev}"

    for v in mesh.vertices:
        c = v.co
        assert c.x == c.x and c.y == c.y and c.z == c.z, \
            f"[{label}] 顶点 {v.index} 含 NaN"
        assert abs(c.x) < 1e6 and abs(c.y) < 1e6 and abs(c.z) < 1e6, \
            f"[{label}] 顶点 {v.index} 坐标爆炸"

    # 网格校验（返回 True 表示发现并修复了非法数据）
    invalid = mesh.validate(verbose=False)
    assert not invalid, f"[{label}] mesh.validate() 报告非法数据"

    area = sum(p.area for p in mesh.polygons)
    assert area > 1e-6, f"[{label}] 总面面积异常: {area}"

    # 朝向：底面落在 z = 0、壳尖高于螺口中心（壳没倒）、法线朝外。
    # 平面螺的壳尖在盘的中平面上，所以不能拿“最高点”当判据。
    zs = [v.co.z for v in mesh.vertices]
    assert abs(min(zs)) < 1e-9, f"[{label}] 最低点不在 z=0: {min(zs)}"
    n_t = full['ring_segments']
    # 最后一环 = 螺口；开了封口时末尾还会多一个封口中心顶点，要跳过
    last = len(mesh.vertices) - 1 - (1 if full['cap_aperture'] else 0)
    lip_z = sum(v.co.z for v in mesh.vertices[last - n_t + 1:last + 1]) / n_t
    tip_z = mesh.vertices[0].co.z
    assert tip_z > lip_z, f"[{label}] 壳尖不高于螺口中心，壳是倒的: {tip_z} / {lip_z}"
    vol = signed_volume(mesh)
    assert vol > 0.0, f"[{label}] 法线朝内（有向体积 {vol}）"

    print(f"  [{label}] OK verts={len(mesh.vertices)} faces={len(mesh.polygons)} "
          f"area={area:.2f} vol={vol:.2f}")
    return mesh


def meridian(p, theta, t):
    """表面点在它所在子午面里的坐标 (沿径向的分量, 高度)。

    不能直接取到轴线的距离：截面带倾角时点会往切向偏一点，
    勾股定理会把这个偏移算进距离里。这里取点在径向单位向量上的投影。
    """
    x, y, z = shell_math.surface_point(p, theta, t)
    return x * math.cos(theta) + y * math.sin(theta), z


def check_no_window(p, label):
    """同一子午面内，下一圈螺环的内缘不得高于上一圈在该处的顶面。

    高于就会在两圈之间漏出能看穿的缝。先取下一圈的内缘，再在上一圈的顶面上
    找径向位置相同的点来比高度，这样带肋（截面半径随 θ 调制）时也成立。
    """
    theta = -3.0 * 2 * math.pi
    x_next, z_next = meridian(p, theta + 2 * math.pi, math.pi)   # 下一圈内缘

    sx, sy, _ = shell_math.spine(p, theta)
    r = math.hypot(sx, sy)                                       # 上一圈的脊线半径
    rho = r * shell_math.effective_whorl_ratio(p)                # 上一圈在该处的截面径向半轴
    if p.profile == 'RIBBED' and p.rib_count > 0:
        rho *= 1.0 + p.rib_amplitude * math.sin(p.rib_count * theta)
    c = (x_next - r) / rho
    assert -1.0 <= c <= 1.0, f"[{label}] 下一圈内缘不在上一圈的径向范围内: {c}"
    x_top, z_top = meridian(p, theta, math.acos(c))              # 上一圈顶面上同径向位置的点
    assert abs(x_top - x_next) <= 1e-9 * max(1.0, x_next), \
        f"[{label}] 两点径向位置不对齐: {x_top} / {x_next}"
    assert z_next <= z_top + 1e-12, \
        f"[{label}] 下一圈内缘高于上一圈顶面，会漏缝: {z_next} > {z_top}"


def check_autofit():
    """自动贴合：径向嵌合公式、竖直叠压公式，以及“不漏缝”的几何不变量。"""
    p = ShellParams()
    g, w, o = p.growth, shell_math.effective_whorl_ratio(p), p.whorl_overlap
    s = shell_math.SUTURE
    assert abs(g * (1.0 - w) - (1.0 + w - s * w)) < 1e-12, "径向嵌合公式不自洽"

    rise = shell_math.effective_pitch(p) * (g - 1.0)       # 每圈升高，除以 R
    half = w * p.ellipse_ratio * math.cos(math.radians(p.tilt_deg))   # 竖直半高，除以 R
    assert abs(rise - (1.0 - o) * half * math.sqrt(1.0 - s * s)) < 1e-12, "竖直叠压公式不自洽"

    # 手动给定时以手动值为准
    p.pitch, p.whorl_ratio = 0.7, 0.3
    assert shell_math.effective_pitch(p) == 0.7 and shell_math.effective_whorl_ratio(p) == 0.3

    # 纯对数螺线：转一圈半径严格放大 growth 倍
    p = ShellParams()
    r0 = math.hypot(*shell_math.spine(p, -4.0)[:2])
    r1 = math.hypot(*shell_math.spine(p, -4.0 + 2 * math.pi)[:2])
    assert abs(r1 / r0 - p.growth) < 1e-9, f"每圈增长率不符: {r1 / r0}"

    # 几何不变量：矮塔、高塔、圆球、平面螺都要不漏缝；叠压率 0 时恰好相切
    for label, kw in (("default", {}), ("tall", dict(growth=1.22, ellipse_ratio=2.6, whorl_overlap=0.12)),
                      ("globular", dict(growth=1.8, ellipse_ratio=1.5, whorl_overlap=0.45)),
                      ("flat", dict(growth=2.3, ellipse_ratio=1.0, whorl_overlap=0.93, shape='CIRCLE'))):
        q = ShellParams()
        for k, v in kw.items():
            setattr(q, k, v)
        check_no_window(q, label)
    q = ShellParams()
    q.whorl_overlap = 0.0
    q.profile = 'SMOOTH'
    theta = -3.0 * 2 * math.pi
    z_top = meridian(q, theta, math.acos(-s))[1]
    z_next = meridian(q, theta + 2 * math.pi, math.pi)[1]
    assert abs(z_next - z_top) < 1e-12, f"叠压率 0 时应恰好相切: {z_next} / {z_top}"

    print(f"  自动贴合 OK  厚度比={w:.3f} 螺距={shell_math.effective_pitch(p):.3f}")


def main():
    print("== 自动贴合 ==")
    check_autofit()

    print("== 注册插件 ==")
    mesh_generator.register()
    assert hasattr(bpy.types, "MESHGEN_OT_add_shell"), "算子类未注册"

    print("== 默认参数 ==")
    run_variant({}, "default")

    print("== 参数变体 ==")
    run_variant(dict(shape='CIRCLE', profile='SMOOTH'), "circle-smooth")
    run_variant(dict(shape='ELLIPSE', profile='SMOOTH', tilt_deg=-25), "ellipse-negtilt")
    run_variant(dict(shape='APERTURE', profile='RIBBED', rib_count=12,
                     rib_amplitude=0.12), "aperture-strongribs")
    run_variant(dict(cap_aperture=True), "capped")
    run_variant(dict(shape='ELLIPSE', twist_deg=45, tilt_deg=-30, n_turns=3.0), "twisted")
    run_variant(dict(growth=2.3, n_turns=3.2, ellipse_ratio=1.0, whorl_overlap=0.93,
                     tilt_deg=0.0, shape='CIRCLE', profile='SMOOTH'), "nautilus-flat")
    run_variant(dict(growth=1.2, n_turns=8.0, ellipse_ratio=2.0, whorl_overlap=0.12,
                     profile='SMOOTH'), "tall-tower")
    run_variant(dict(growth=2.6, n_turns=6.5, whorl_ratio=0.55, pitch=0.05),
                "manual-override")
    run_variant(dict(segments_per_turn=16, ring_segments=8), "lowpoly")

    print("== 预设 ==")
    for key, meta in presets.PRESETS.items():
        run_variant(dict(meta['params']), f"preset-{key}")

    print("== 注销 / 重注册 ==")
    mesh_generator.unregister()
    mesh_generator.register()
    res = bpy.ops.meshgen.add_shell()
    assert res == {'FINISHED'}
    print("  重注册后再执行 OK")

    print("SMOKE_OK")


try:
    main()
except AssertionError as e:
    print(f"SMOKE_FAIL: {e}")
    sys.exit(1)
except Exception as e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    print(f"SMOKE_FAIL: {e}")
    sys.exit(1)
