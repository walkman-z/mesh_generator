"""蝴蝶结与多角星预览渲染：默认值 + 全部预设。

输出 renders/bow_*.png、renders/star_*.png。
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
sys.path.insert(0, WS + r"\tests")

import bpy  # noqa: E402
import render_utils as u  # noqa: E402

src = open(WS + r"\tests\render_utils.py", encoding="utf-8").read()


def add(op, params):
    mod, fn = op.split(".")
    res = getattr(getattr(bpy.ops, mod), fn)(**params)
    assert res == {'FINISHED'}, res
    return bpy.context.view_layer.objects.active


def main():
    u.setup()

    # 蝴蝶结：默认 + 预设
    from mesh_generator import bow_presets
    cases = [("default", {})]
    cases += [(k.lower(), dict(meta['params'])) for k, meta in bow_presets.PRESETS.items()]
    for name, params in cases:
        u.clear_scene()
        obj = add("meshgen.add_bow", params)
        obj.color = u.SKIN
        u.set_solid()
        pts = u.world_points([obj])
        u.point_camera(pts, 18, -35, margin=1.08, lens=50)
        u.render(f"bow_{name}_iso.png")
        u.point_camera(pts, 4, -90, margin=1.06, lens=55)
        u.render(f"bow_{name}_front.png")
        u.point_camera(pts, 78, 0, margin=1.06, lens=50)
        u.render(f"bow_{name}_top.png")

    # 多角星：默认 + 预设
    from mesh_generator import star_presets
    scases = [("default", {})]
    scases += [(k.lower(), dict(meta['params'])) for k, meta in star_presets.PRESETS.items()]
    for name, params in scases:
        u.clear_scene()
        obj = add("meshgen.add_star", params)
        obj.color = u.SKIN
        u.set_solid()
        pts = u.world_points([obj])
        u.point_camera(pts, 30, -30, margin=1.08, lens=50)
        u.render(f"star_{name}_iso.png")
        u.point_camera(pts, 70, 0, margin=1.06, lens=50)
        u.render(f"star_{name}_top.png")

    print("RENDER_DONE")


main()
