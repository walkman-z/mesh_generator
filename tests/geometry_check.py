"""几何健全性校验：法线朝外、流形边、包围盒合理。

用法同 smoke_test.py（隔离环境，仓库根目录执行）。
"""

import math
import random
import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)

import bpy  # noqa: E402

import mesh_generator  # noqa: E402
from mesh_generator import shell_math  # noqa: E402
from mesh_generator.shell_math import ShellParams  # noqa: E402


def build_params():
    p = ShellParams()
    return p


def main():
    mesh_generator.register()

    # --- 1) 纯数学层：法线应朝外（与径向+竖直的合方向一致） ---
    p = build_params()
    random.seed(42)
    bad = 0
    theta_min, theta_max = shell_math.theta_range(p)
    for _ in range(2000):
        theta = random.uniform(theta_min + 0.5, theta_max - 0.01)
        t = random.uniform(0, 2 * math.pi)
        # 数值法线：对 theta/t 各偏移求叉积
        eps = 1e-3
        s_tt = shell_math.surface_point(p, theta, t)
        s_te = shell_math.surface_point(p, theta + eps, t)
        s_et = shell_math.surface_point(p, theta, t + eps)
        du = [s_te[k] - s_tt[k] for k in range(3)]
        dv = [s_et[k] - s_tt[k] for k in range(3)]
        nrm = (du[1]*dv[2] - du[2]*dv[1],
               du[2]*dv[0] - du[0]*dv[2],
               du[0]*dv[1] - du[1]*dv[0])
        # 期望外向方向：从脊线中心指向表面点的方向
        # 近似用 XY 径向 + Z 的一部分
        cx, cy, cz = shell_math.spine(p, theta)
        out = [s_tt[0] - cx, s_tt[1] - cy, s_tt[2] - cz]
        dot = sum(nrm[k] * out[k] for k in range(3))
        if dot < 0:
            bad += 1
    # 容忍少量负值（内肋根部区域），但应 < 15%
    ratio = bad / 2000
    print(f"数学层法线反向比例: {ratio:.3%}")
    assert ratio < 0.15, f"法线反向比例过高: {ratio:.2%}"

    # --- 2) 网格层：每条非流形边检查 + 尖端/开口处边使用计数 ---
    bpy.ops.meshgen.add_shell()
    obj = [o for o in bpy.context.scene.objects if o.type == 'MESH'][-1]
    mesh = obj.data

    edge_users = {}
    for poly in mesh.polygons:
        v = poly.vertices
        for k in range(len(v)):
            a, b = v[k], v[(k + 1) % len(v)]
            key = (min(a, b), max(a, b))
            edge_users[key] = edge_users.get(key, 0) + 1

    boundary = sum(1 for c in edge_users.values() if c == 1)
    nonmanifold = sum(1 for c in edge_users.values() if c > 2)
    print(f"边界边: {boundary}（开口环，预期 = ring_segments）")
    print(f"非流形边: {nonmanifold}（预期 0）")
    assert nonmanifold == 0, f"存在非流形边 {nonmanifold} 条"
    assert boundary in (0, p.ring_segments), \
        f"边界边数量异常: {boundary}"

    # --- 3) 尖端是否收口：顶点 0 是尖端，应贴近轴线、高于螺口中心，
    #         且到轴线的距离远小于螺口环 ---
    tip_v = mesh.vertices[0].co
    n_t = p.ring_segments
    lip = [v.co for v in mesh.vertices[-n_t:]]          # 最后一环 = 螺口
    tip_r = math.hypot(tip_v.x, tip_v.y)
    lip_r = sum(math.hypot(c.x, c.y) for c in lip) / n_t
    print(f"尖端到轴线 {tip_r:.4f}，螺口环到轴线 {lip_r:.4f}，尖端高度 {tip_v.z:.3f}")
    assert tip_r < 0.1 * lip_r, f"尖端未收口: {tip_r} / {lip_r}"
    # 壳尖高于螺口环的中心即为正放；平面螺的壳尖在盘的中平面上，
    # 不一定高于螺口环上的每一点，所以拿环的中心比较。
    assert tip_v.z > sum(c.z for c in lip) / n_t, "尖端不在螺口上方，壳是倒的"

    print("GEOM_OK")


try:
    main()
except AssertionError as e:
    print(f"GEOM_FAIL: {e}")
    sys.exit(1)
except Exception as e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    print(f"GEOM_FAIL: {e}")
    sys.exit(1)
