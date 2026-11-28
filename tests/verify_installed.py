"""从本机 Blender 的 addons 目录导入“已安装的那份”插件，并把两个算子和全部预设跑一遍。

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

    from mesh_generator import presets, skirt_presets

    mesh_generator.register()
    count = 0
    for operator in (bpy.ops.meshgen.add_shell, bpy.ops.meshgen.add_ruffle_skirt):
        assert operator() == {'FINISHED'}
        count += 1
    for meta in presets.PRESETS.values():
        assert bpy.ops.meshgen.add_shell(**meta['params']) == {'FINISHED'}
        count += 1
    for meta in skirt_presets.PRESETS.values():
        assert bpy.ops.meshgen.add_ruffle_skirt(**meta['params']) == {'FINISHED'}
        count += 1
    mesh_generator.unregister()

    assert listing(package_dir) == before, "验证过程中已安装目录里多了或少了文件"
    meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.name != 'Cube']
    print(f"INSTALLED_OK {package_dir}")
    print(f"  Blender {bpy.app.version_string}，{len(before)} 个文件，{count} 次生成全部成功，"
          f"目录内容未变")


try:
    main()
except AssertionError as e:
    print(f"INSTALLED_FAIL: {e}")
    sys.exit(1)
