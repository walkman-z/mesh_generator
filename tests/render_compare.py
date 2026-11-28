"""并排对比：最左 = 用户手作样例，右边三件是不同参数的生成结果。

同一相机、同一 Workbench 设置。输出 renders/compare_*.png。
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
sys.path.insert(0, WS + r"\tests")

import bpy  # noqa: E402
import render_utils as u  # noqa: E402

src = open(WS + r"\tests\render_frill.py", encoding="utf-8").read().split("\ndef main():")[0]
_ns = {}
exec(compile(src, "frill_head", "exec"), _ns)
make_flared_skirt, add_frill, measure = (
    _ns["make_flared_skirt"], _ns["add_frill"], _ns["measure"])

SAMPLE = r"D:\tmp\curve.blend"
SKIN = (0.86, 0.76, 0.62, 1.0)

VARIANTS = [
    ("A_default", dict()),
    ("B_soft", dict(peak_width=0.72, crease_smooth=0.55, waves_big=10)),
    ("C_deep", dict(peak_width=0.85, crease_smooth=0.15, amp_big=0.95)),
]


def prepare_sample():
    """打开样例文件，只留 Circle，挪到最左侧并统一材质色。"""
    bpy.ops.wm.open_mainfile(filepath=SAMPLE)
    keep = bpy.data.objects["Circle"]
    for ob in list(bpy.data.objects):
        if ob is not keep:
            bpy.data.objects.remove(ob, do_unlink=True)
    keep.color = SKIN
    keep.location.x = -4.5


def main():
    # open_mainfile 会整场换掉场景，render_utils 缓存的 scene 会失效，
    # 所以先换文件，再直接取新场景并赋给 render_utils。
    prepare_sample()
    import mesh_generator
    mesh_generator.register()
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.image_settings.file_format = 'PNG'
    u.scene = scene
    ref = bpy.data.objects["Circle"]

    objs = [ref]
    for i, (name, over) in enumerate(VARIANTS):
        obj = make_flared_skirt()
        params = dict(waves_big=12, waves_small=0, amp_small=0.0, amp_big=0.85,
                      peak_width=0.80, crease_smooth=0.25,
                      levels=2, rows_per_level=3)
        params.update(over)
        s = add_frill(obj, params)
        print(name, end="")
        measure(obj, s)
        k = 1.0 / 1.10                      # 与样例内圈半径同一尺度
        obj.scale = (k, k, k)
        obj.location = (-1.5 + 3.0 * i, 0.0, 1.30 * k - 0.02)
        obj.color = SKIN
        objs.append(obj)
    bpy.context.view_layer.update()

    u.set_solid()
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    u.point_camera(pts, 10, -14, margin=1.04, lens=50)
    u.render("compare_edge.png", 1800, 700)
    u.point_camera(pts, 76, 0, margin=1.04, lens=50)
    u.render("compare_top.png", 1800, 700)
    print("COMPARE_DONE")


main()
