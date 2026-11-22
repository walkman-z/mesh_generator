"""渲染预览：生成若干参数变体的 PNG，供人工/代理检查形状。

用法（Git Bash，仓库根目录）：
  mkdir -p .blender_test/scripts renders
  export BLENDER_USER_SCRIPTS=... （见 AGENTS.md）
  blender --background --factory-startup --python tests/render_preview.py
"""

import math
import os
import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import mesh_generator  # noqa: E402

OUT = os.path.join(WS, "renders")

VARIANTS = [
    ("default", {}),
    ("ribs", dict(profile='RIBBED', rib_amplitude=0.10, rib_count=9)),
    ("tower", dict(growth=1.55, n_turns=7.0, pitch=0.55, whorl_ratio=0.5,
                   shape='ELLIPSE', profile='RIBBED', rib_count=14,
                   rib_amplitude=0.04, tilt_deg=8)),
    ("flat", dict(growth=1.5, n_turns=5.5, pitch=0.22, whorl_ratio=0.62,
                  shape='APERTURE', profile='RIBBED', rib_count=11,
                  rib_amplitude=0.06, tilt_deg=20)),
]


def clear_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def add_shell(kw):
    res = bpy.ops.meshgen.add_shell(**kw)
    assert res == {'FINISHED'}
    objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    return objs[-1]


def frame_object(obj):
    """创建看向物体包围盒中心的相机，返回相机对象。"""
    bb = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    # 用所有角的均值做中心
    cx = sum(v.x for v in bb) / 8
    cy = sum(v.y for v in bb) / 8
    cz = sum(v.z for v in bb) / 8
    max_dim = max(
        max(v.x for v in bb) - min(v.x for v in bb),
        max(v.y for v in bb) - min(v.y for v in bb),
        max(v.z for v in bb) - min(v.z for v in bb),
    )
    dist = max(max_dim, 0.1) * 1.35

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 60
    cam = bpy.data.objects.new("Cam", cam_data)
    bpy.context.scene.collection.objects.link(cam)

    el, az = math.radians(28), math.radians(-55)
    cam.location = Vector((
        cx + dist * math.cos(el) * math.sin(az),
        cy - dist * math.cos(el) * math.cos(az),
        cz + dist * math.sin(el),
    ))

    empty = bpy.data.objects.new("Target", None)
    empty.location = (cx, cy, cz)
    bpy.context.scene.collection.objects.link(empty)

    con = cam.constraints.new(type='TRACK_TO')
    con.target = empty
    con.track_axis = 'TRACK_NEGATIVE_Z'
    con.up_axis = 'UP_Y'
    return cam


def main():
    os.makedirs(OUT, exist_ok=True)
    mesh_generator.register()

    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = 800
    scene.render.resolution_y = 800
    scene.render.image_settings.file_format = 'PNG'
    try:
        scene.display.shading.light = 'STUDIO'
        scene.display.shading.color_type = 'OBJECT'
    except AttributeError:
        pass

    for name, kw in VARIANTS:
        clear_scene()
        obj = add_shell(kw)
        try:
            obj.color = (0.86, 0.76, 0.62, 1.0)
        except Exception:
            pass
        cam = frame_object(obj)
        scene.camera = cam
        path = os.path.join(OUT, f"shell_{name}.png")
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print(f"rendered: {path}")

    print("RENDER_DONE")


main()
