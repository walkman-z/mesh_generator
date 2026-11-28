"""检查面板 draw() 里用到的图标名在当前 Blender 中确实存在。

无头模式不会执行面板绘制，图标名写错要到界面上才报错，所以扫一遍源码提前抓住。
用法：bash tests/run_tests.sh
"""

import os
import re
import sys

WS = r"D:\DEEPSEEK\网格生成器"

import bpy  # noqa: E402


def main():
    icons = {it.identifier for it in
             bpy.types.UILayout.bl_rna.functions['label'].parameters['icon'].enum_items}
    pattern = re.compile(r"""icon\s*=\s*['"]([A-Z0-9_]+)['"]""")
    total, missing = 0, []
    folder = os.path.join(WS, 'mesh_generator')
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.py'):
            continue
        with open(os.path.join(folder, name), encoding='utf-8') as f:
            for m in pattern.finditer(f.read()):
                total += 1
                if m.group(1) not in icons:
                    missing.append(f"{name}: {m.group(1)}")
    assert not missing, "不存在的图标名: " + ", ".join(missing)
    print(f"ICON_CHECK_OK ({total} 个图标名)")


try:
    main()
except AssertionError as e:
    print(f"ICON_CHECK_FAIL: {e}")
    sys.exit(1)
