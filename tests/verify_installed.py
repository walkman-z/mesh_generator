"""从本机 Blender 的 addons 目录导入“已安装的那份”插件，把两个算子、全部预设和实时调参跑一遍。

用法（Git Bash，仓库根目录）。必须是隔离环境，并且禁止写字节码，
否则会读写用户的真实配置、或往用户目录里写 __pycache__：
  export BLENDER_USER_SCRIPTS="<仓库>/.blender_test/scripts"
  export BLENDER_USER_CONFIG="<仓库>/.blender_test/config"
  export BLENDER_USER_EXTENSIONS="<仓库>/.blender_test/extensions"
  PYTHONDONTWRITEBYTECODE=1 blender --background --factory-startup --python tests/verify_installed.py

脚本开头有防呆断言：环境不满足就直接中止，不会碰到真实配置。
"""

import os
import sys

sys.dont_write_bytecode = True   # 必须在导入插件之前设置

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)
DEFAULT_ADDONS = r"D:\SOFTWEAR\blender-userdata-5.2\scripts\addons"


def guard():
    for name in ("BLENDER_USER_SCRIPTS", "BLENDER_USER_CONFIG", "BLENDER_USER_EXTENSIONS"):
        value = os.environ.get(name, "").replace("\\", "/")
        assert value and "/.blender_test/" in value, f"{name} 没有指向隔离目录，中止"
    assert os.environ.get("PYTHONDONTWRITEBYTECODE") == "1", "没有设置 PYTHONDONTWRITEBYTECODE=1，中止"


def repo_version():
    """仓库里 __init__.py 的版本号，用来与已安装的那份比对。"""
    import re
    text = open(os.path.join(WS, "mesh_generator", "__init__.py"), encoding="utf-8").read()
    m = re.search(r'"version":\s*\((\d+),\s*(\d+),\s*(\d+)\)', text)
    return tuple(int(x) for x in m.groups()) if m else None


def listing(folder):
    return sorted(os.path.relpath(os.path.join(root, name), folder)
                  for root, _dirs, names in os.walk(folder) for name in names)


def main():
    guard()
    addons = os.environ.get("MESHGEN_INSTALLED_ADDONS", DEFAULT_ADDONS)
    package_dir = os.path.join(addons, "mesh_generator")
    assert os.path.isdir(package_dir), f"插件没有装在 {package_dir}"
    before = listing(package_dir)

    import bpy
    sys.path.insert(0, addons)
    import mesh_generator
    loaded_from = os.path.dirname(os.path.abspath(mesh_generator.__file__))
    assert os.path.normcase(loaded_from) == os.path.normcase(os.path.abspath(package_dir)), \
        f"导入到的不是已安装的那份：{loaded_from}"

    from mesh_generator import (bolt_presets, bow_presets, button_presets,
                                fan_presets, gear_presets, gem_presets,
                                nut_presets, presets, star_presets,
                                umbrella_presets, glasses_presets, pumpkin_presets)

    mesh_generator.register()
    count = 0
    # 每个生成器至少新建一次
    for operator in (bpy.ops.meshgen.add_shell, bpy.ops.meshgen.add_bow,
                     bpy.ops.meshgen.add_star, bpy.ops.meshgen.add_gem,
                     bpy.ops.meshgen.add_fan, bpy.ops.meshgen.add_umbrella,
                     bpy.ops.meshgen.add_gear, bpy.ops.meshgen.add_bolt,
                     bpy.ops.meshgen.add_nut, bpy.ops.meshgen.add_button,
                     bpy.ops.meshgen.add_glasses, bpy.ops.meshgen.add_pumpkin):
        assert operator() == {'FINISHED'}
        count += 1
    # 全部预设都要能生成
    for op_name, preset_mod in (("add_shell", presets),
                                ("add_bow", bow_presets),
                                ("add_star", star_presets),
                                ("add_gem", gem_presets),
                                ("add_fan", fan_presets),
                                ("add_umbrella", umbrella_presets),
                                ("add_gear", gear_presets),
                                ("add_bolt", bolt_presets),
                                ("add_nut", nut_presets),
                                ("add_button", button_presets),
                                ("add_glasses", glasses_presets),
                                ("add_pumpkin", pumpkin_presets)):
        op = getattr(bpy.ops.meshgen, op_name)
        for meta in preset_mod.PRESETS.values():
            assert op(**meta['params']) == {'FINISHED'}
            count += 1

    # 实时调参：参数存在物体上，一改动就重建网格；N 面板已注册
    assert bpy.types.VIEW3D_PT_mesh_generator.is_registered, "已安装的版本没有 N 面板"
    assert hasattr(bpy.ops.meshgen, "wave_edges"), "已安装的版本没有波浪化算子"
    assert bpy.ops.meshgen.add_shell(segments_per_turn=12, ring_segments=8) == {'FINISHED'}
    obj = bpy.context.view_layer.objects.active
    before_live = len(obj.data.vertices)
    obj.meshgen_shell.n_turns = 9.0
    assert obj.meshgen_shell.is_generated, "新建的物体没有存下参数"
    assert len(obj.data.vertices) > before_live, "改了参数之后网格没有重建"
    count += 1
    assert bpy.ops.meshgen.add_umbrella(ribs=8, show_ribs=True) == {'FINISHED'}
    umb = bpy.context.view_layer.objects.active
    assert umb.meshgen_umbrella.is_generated, "雨伞没有存下参数"
    count += 1
    # 已安装的那份必须是仓库当前版本。之前漏升版本号，这个检查能立刻发现：
    # 文件内容虽然更新了，但界面上的版本号还停在旧值会让人以为没装上。
    want = repo_version()
    got = tuple(mesh_generator.bl_info.get("version", ()))
    assert want is None or got == want,         f"已安装版本 {got} 与仓库版本 {want} 不一致（是不是忘了升 bl_info 的 version？）"
    want_str = ".".join(str(x) for x in got)

    mesh_generator.unregister()

    assert listing(package_dir) == before, "验证过程中已安装目录里多了或少了文件"
    print(f"INSTALLED_OK {package_dir}")
    print(f"  Blender {bpy.app.version_string}，版本 {want_str}，{len(before)} 个文件，"
          f"{count} 次生成全部成功，实时调参可用，目录内容未变")


try:
    main()
except AssertionError as e:
    print(f"INSTALLED_FAIL: {e}")
    sys.exit(1)
