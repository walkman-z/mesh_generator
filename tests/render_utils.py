"""预览渲染的公共部分：场景设置、相机取景、线框化、输出。

供各 render_*.py 脚本共用，本身不执行渲染。
"""

import math
import os

import bpy
from mathutils import Vector

WS = r"D:\DEEPSEEK\网格生成器"
OUT = os.path.join(WS, "renders")

CYAN = (0.45, 0.95, 0.95, 1.0)
GREY = (0.80, 0.80, 0.80, 1.0)
SKIN = (0.86, 0.76, 0.62, 1.0)

scene = bpy.context.scene


def setup():
    """注册插件并设置 Workbench 渲染，返回场景。"""
    import mesh_generator
    mesh_generator.register()
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.image_settings.file_format = 'PNG'
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 900
    return scene


def clear_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def add_skirt(kw, x=0.0, y=0.0):
    res = bpy.ops.meshgen.add_ruffle_skirt(**kw)
    assert res == {'FINISHED'}
    obj = bpy.context.view_layer.objects.active
    obj.location = (x, y, 0.0)
    obj.color = SKIN
    return obj


def add_shell(kw, x=0.0, y=0.0, size=None):
    """生成海螺。给了 size 时把包围盒最大边缩放到该尺寸，并把最低点落到 z=0。

    不同参数的海螺尺寸差别很大，并排对比时需要统一大小。
    """
    res = bpy.ops.meshgen.add_shell(**kw)
    assert res == {'FINISHED'}
    obj = bpy.context.view_layer.objects.active
    obj.color = SKIN
    co = [v.co for v in obj.data.vertices]
    if size is not None:
        ext = max(max(c[i] for c in co) - min(c[i] for c in co) for i in range(3))
        obj.scale = (size / ext,) * 3
    obj.location = (x, y, -min(c.z for c in co) * obj.scale[0])
    return obj


def to_wireframe(obj, color, thickness):
    """把实体对象换成只剩线框的副本（原对象不参与渲染）。"""
    wire = obj.copy()
    wire.data = obj.data.copy()
    scene.collection.objects.link(wire)
    mod = wire.modifiers.new("Wire", 'WIREFRAME')
    mod.thickness = thickness
    mod.use_replace = True
    mod.use_even_offset = False
    mod.use_relative_offset = False
    mod.use_boundary = True
    wire.color = color
    obj.hide_render = True
    return wire


def set_flat_dark():
    """线框图：平光纯色 + 近黑背景。"""
    sh = scene.display.shading
    sh.light = 'FLAT'
    sh.color_type = 'OBJECT'
    sh.show_cavity = False
    sh.show_object_outline = False
    sh.background_type = 'VIEWPORT'
    sh.background_color = (0.012, 0.012, 0.014)


def set_solid():
    """实体着色：棚灯 + 空腔 + 轮廓线。"""
    sh = scene.display.shading
    sh.light = 'STUDIO'
    sh.color_type = 'OBJECT'
    sh.show_cavity = True
    sh.cavity_type = 'BOTH'
    sh.show_object_outline = True
    sh.object_outline_color = (0.0, 0.0, 0.0)
    sh.background_type = 'VIEWPORT'
    sh.background_color = (0.16, 0.16, 0.17)


def world_points(objs, pred=None):
    # 刚改过 location 时 matrix_world 还是旧值，先让依赖图更新一次
    bpy.context.view_layer.update()
    pts = []
    for o in objs:
        pts += [o.matrix_world @ v.co for v in o.data.vertices if pred is None or pred(v.co)]
    return pts


def point_camera(pts, elev_deg, azim_deg, margin=1.15, aspect=None, lens=50):
    """放一台相机，让给定的点全部落在画面内。

    elev / azim 为相机相对包围盒中心的仰角、方位角（方位角 0 在正前方 -Y）。
    margin 为留白，1.0 表示恰好贴边。距离按视锥反解，不会裁掉物体。
    aspect 为画幅宽高比，默认取场景当前的渲染分辨率。
    """
    if aspect is None:
        aspect = (scene.render.resolution_x * scene.render.pixel_aspect_x /
                  (scene.render.resolution_y * scene.render.pixel_aspect_y))
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center = (lo + hi) * 0.5

    el, az = math.radians(elev_deg), math.radians(azim_deg)
    dirv = Vector((math.cos(el) * math.sin(az), -math.cos(el) * math.cos(az), math.sin(el)))
    rot = (-dirv).to_track_quat('-Z', 'Y').to_euler()
    basis = rot.to_matrix()
    right, up, fwd = (basis @ Vector(v) for v in ((1, 0, 0), (0, 1, 0), (0, 0, -1)))
    tan_h = 18.0 / lens          # 36mm 传感器
    tan_v = tan_h / aspect

    dist = 0.0
    for p in pts:
        q = p - center
        depth0 = q.dot(fwd)
        dist = max(dist,
                   abs(q.dot(right)) * margin / tan_h - depth0,
                   abs(q.dot(up)) * margin / tan_v - depth0)

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = lens
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = center + dirv * dist
    cam.rotation_euler = rot
    scene.camera = cam


def render(name, width=1200, height=900):
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.filepath = os.path.join(OUT, name)
    bpy.ops.render.render(write_still=True)
    print("rendered:", scene.render.filepath)
