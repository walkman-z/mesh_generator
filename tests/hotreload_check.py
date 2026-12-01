"""热重载检查：从磁盘加载新代码、失败时回退旧代码、注销后可重新注册。

用法：bash tests/run_tests.sh
这个测试会临时改写**隔离目录里的副本**，不碰仓库和用户配置。
"""

import os
import re
import shutil
import sys
import tempfile

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)

# 把插件复制到临时目录，改副本而不是仓库本体
tmp = tempfile.mkdtemp(prefix="meshgen_hot_")
addons = os.path.join(tmp, "addons")
os.makedirs(addons)
shutil.copytree(os.path.join(WS, "mesh_generator"),
                os.path.join(addons, "mesh_generator"),
                ignore=shutil.ignore_patterns("__pycache__"))
sys.path.insert(0, addons)

import bpy  # noqa: E402
import mesh_generator  # noqa: E402

mesh_generator.register()
ver0 = mesh_generator.bl_info["version"]
print(f"  初始版本 {ver0}，算子可用：{hasattr(bpy.ops.meshgen, 'wave_edges')}")

# 改写副本：加一个标记常量 + 改版本号
hot = os.path.join(addons, "mesh_generator", "hotreload.py")
with open(hot, "a", encoding="utf-8") as f:
    f.write("\n\nMARKER = 'NEW_CODE_LOADED'\n")
init = os.path.join(addons, "mesh_generator", "__init__.py")
src = open(init, encoding="utf-8").read()
# 版本号随插件升级会变，用正则替换而不是写死旧值
src, count = re.subn(r'"version": \(\d+, \d+, \d+\)', '"version": (7, 7, 7)', src, count=1)
assert count == 1, "没能找到 bl_info 里的 version 行"
open(init, "w", encoding="utf-8").write(src)

from mesh_generator import hotreload  # noqa: E402
ok, err = hotreload.reload_package("mesh_generator")
assert ok, f"重载应成功: {err}"
new = sys.modules["mesh_generator"]
assert new.bl_info["version"] == (7, 7, 7), \
    f"重载后版本应为 7.7.7（说明读到了磁盘新代码），实际 {new.bl_info['version']}"
assert hasattr(sys.modules["mesh_generator.hotreload"], "MARKER"), \
    "新加的常量没加载进来，说明没有真正重读磁盘"
assert hasattr(bpy.ops.meshgen, "wave_edges"), "重载后算子应仍可用"
assert hasattr(bpy.types.Object, "meshgen_wave"), "重载后参数组应仍在"
print("  重载成功：版本号变了、新代码生效、算子与参数组都还在")

# 写坏一个文件，应回退旧代码且界面仍可用
bad = os.path.join(addons, "mesh_generator", "wave_math.py")
orig = open(bad, encoding="utf-8").read()
open(bad, "w", encoding="utf-8").write("def broken(:\n    pass\n")
ok2, err2 = hotreload.reload_package("mesh_generator")
assert not ok2, "写坏的代码不该重载成功"
assert "SyntaxError" in err2, f"错误信息里应有 SyntaxError: {err2[:200]}"
assert hasattr(bpy.ops.meshgen, "add_gem"), "失败后旧代码应回退，算子仍可用"
assert hasattr(bpy.types.Object, "meshgen_gem"), "失败后参数组应仍在"
print("  失败回退：语法错误被捕获、旧代码恢复、界面仍可用")

# 恢复后应能再次成功重载
open(bad, "w", encoding="utf-8").write(orig)
ok3, err3 = hotreload.reload_package("mesh_generator")
assert ok3, f"恢复后应能重载: {err3}"
assert hasattr(bpy.ops.meshgen, "add_gem")
print("  恢复文件后可再次重载成功")

# 偏好设置页存在（面板写坏时的救命入口）。
# 注意：必须从**重载之后**的模块里取类对象——重载前的 hotreload 变量指向的是
# 旧模块，它的类已经被注销了。Blender 5.2 里 AddonPreferences 也不挂到
# bpy.types 命名空间，只能看类对象的 is_registered。
hot_new = sys.modules["mesh_generator.hotreload"]
assert hot_new.MESHGEN_AP_reload.is_registered, "偏好设置页应已注册"
assert hasattr(bpy.ops.meshgen, "reload"), "重新加载算子应存在"
print("  偏好设置页已注册、重载算子可用（N 面板坏了也能从这里重载）")

shutil.rmtree(tmp, ignore_errors=True)
print("HOTRELOAD_OK")
