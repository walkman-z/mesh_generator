"""隔离环境冒烟测试：注册插件、执行算子、校验网格拓扑与参数。

用法（Git Bash，仓库根目录）：
  export BLENDER_USER_SCRIPTS=... （见 AGENTS.md）
  blender --background --factory-startup --python tests/smoke_test.py
"""

import math
import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)

import bpy  # noqa: E402

import mesh_generator  # noqa: E402

DEFAULTS = dict(
    a=1.0, growth=1.9, n_turns=4.5, pitch=0.32,
    whorl_ratio=0.42, shape='APERTURE', ellipse_ratio=0.70,
    aperture_pinch=0.35, tilt_deg=14.0, twist_deg=0.0,
    profile='RIBBED', rib_amplitude=0.05, rib_count=9,
    cap_aperture=False, segments_per_turn=64, ring_segments=32, scale=1.0,
)


def expected_counts(kw):
    """根据参数推导期望的顶点数与面数（与 shell_math.build_mesh_data 对应）。"""
    n_theta = max(8, int(math.ceil(kw['n_turns'] * kw['segments_per_turn'])))
    n_t = max(8, kw['ring_segments'])
    verts = 1 + (n_theta + 1) * n_t + (1 if kw['cap_aperture'] else 0)
    faces = n_t * (1 + n_theta) + (n_t if kw['cap_aperture'] else 0)
    return verts, faces


def run_variant(kw, label):
    import copy
    full = copy.deepcopy(DEFAULTS)
    full.update(kw)
    before = set(bpy.data.objects.keys())
    res = bpy.ops.meshgen.add_shell(**kw)
    assert res == {'FINISHED'}, f"[{label}] 算子未成功: {res}"
    new_names = [n for n in bpy.data.objects.keys() if n not in before]
    assert len(new_names) == 1, f"[{label}] 应只生成 1 个对象, 得到 {new_names}"
    obj = bpy.data.objects[new_names[0]]

    mesh = obj.data
    ev, ef = expected_counts(full)
    assert len(mesh.vertices) == ev, \
        f"[{label}] 顶点数 {len(mesh.vertices)} != 期望 {ev}"
    assert len(mesh.polygons) == ef, \
        f"[{label}] 面数 {len(mesh.polygons)} != 期望 {ef}"

    # NaN / Inf 检查
    for v in mesh.vertices:
        c = v.co
        assert c.x == c.x and c.y == c.y and c.z == c.z, \
            f"[{label}] 顶点 {v.index} 含 NaN"
        assert abs(c.x) < 1e6 and abs(c.y) < 1e6 and abs(c.z) < 1e6, \
            f"[{label}] 顶点 {v.index} 坐标爆炸"

    # 网格校验（返回 True 表示发现并修复了非法数据）
    invalid = mesh.validate(verbose=False)
    assert not invalid, f"[{label}] mesh.validate() 报告非法数据"

    # 总面积应为正
    area = sum(p.area for p in mesh.polygons)
    assert area > 1e-6, f"[{label}] 总面面积异常: {area}"

    print(f"  [{label}] OK  verts={len(mesh.vertices)} faces={len(mesh.polygons)} area={area:.2f}")
    return obj


def main():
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
    run_variant(dict(shape='APERTURE', profile='RIBBED', cap_aperture=True),
                "capped")
    run_variant(dict(shape='ELLIPSE', twist_deg=45, tilt_deg=-30, n_turns=3.0),
                "twisted")
    run_variant(dict(growth=2.6, n_turns=6.5, whorl_ratio=0.55, pitch=0.05),
                "flat-spiral")
    run_variant(dict(growth=1.15, n_turns=9.0, whorl_ratio=0.85, pitch=0.6),
                "tall-tower")
    run_variant(dict(segments_per_turn=16, ring_segments=8), "lowpoly")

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
