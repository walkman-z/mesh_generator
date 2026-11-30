"""热重载：从磁盘重新加载本插件，不用重启 Blender。

开发流程：改代码 → `python tools/install_local.py` 装到用户目录 → 点 N 面板或
插件偏好设置里的「重新加载插件」，新代码立刻生效。

做的是三件事，顺序不能换：
1. 调用当前版本自己的 unregister()，把类、PointerProperty、面板全部注销干净；
2. 把本包（含全部子模块）从 sys.modules 里删掉——不删的话 import 会直接命中
   内存里的旧模块，读不到磁盘上的新代码；
3. 重新 import 并 register()。

**为什么要用定时器延迟**：这个按钮的算子本身属于即将被注销的模块。如果在
execute 里直接注销自己，正在栈上的类会变成悬空引用（严重时崩 Blender）。
延迟到下一个 tick 再做，操作符就已经正常返回了。

**失败了怎么办**：如果新代码有语法错误，import 会抛异常。此时会把旧模块重新
注册回来（旧代码还在内存里），界面不至于变成一片空白，并把错误打出来。
真要彻底恢复，用 Blender 自带的 F3 > Reload Scripts。
"""

import importlib
import sys
import traceback

import bpy
from bpy.types import AddonPreferences, Operator

# 最近一次重载的结果，面板上显示（成功时本模块会被替换，所以只在失败时有用）
LAST_RESULT = ""


def package_name():
    """本插件包的模块名（"mesh_generator"）。"""
    return __package__


def _purge_modules(package):
    """把包和它的所有子模块从 sys.modules 里删掉，逼 import 去读磁盘。"""
    for name in [n for n in list(sys.modules)
                 if n == package or n.startswith(package + ".")]:
        sys.modules.pop(name, None)


def reload_package(package=None):
    """注销 → 清缓存 → 重新导入并注册。返回 (ok, 错误信息)。"""
    global LAST_RESULT
    package = package or package_name()
    old = sys.modules.get(package)
    try:
        if old is not None:
            old.unregister()
    except Exception:                      # noqa: BLE001 - 注销失败也要继续尝试
        traceback.print_exc()

    try:
        _purge_modules(package)
        module = importlib.import_module(package)
        module.register()
    except Exception:                      # noqa: BLE001
        err = traceback.format_exc()
        # 回退：把旧代码重新注册回来，至少界面还能用
        try:
            if old is not None:
                old.register()
        except Exception:                  # noqa: BLE001
            err += "\n（旧版本也没能恢复，请用 F3 > Reload Scripts）"
        LAST_RESULT = err
        print("[网格生成器] 重新加载失败：\n" + err)
        return False, err

    LAST_RESULT = ""
    # 让所有 3D 视图重画，新注册的面板立刻出现
    try:
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()
    except Exception:                      # noqa: BLE001 - 无头模式下没有窗口
        pass
    return True, ""


def loaded_version():
    """当前内存里这份代码的版本号（重载后会变成磁盘上的新版本）。"""
    module = sys.modules.get(package_name())
    info = getattr(module, "bl_info", None) if module is not None else None
    if not info:
        return "?"
    return ".".join(str(x) for x in info.get("version", ("?",)))


def _report_popup(title, lines, icon='ERROR'):
    """在界面上弹一个小窗显示结果（定时器里不能用 self.report）。"""
    def draw(menu, context):
        for line in lines[:12]:
            menu.layout.label(text=line)
    try:
        bpy.context.window_manager.popup_menu(draw, title=title, icon=icon)
    except Exception:                      # noqa: BLE001 - 无头模式没有窗口
        pass


class MESHGEN_OT_reload(Operator):
    """从磁盘重新加载本插件。改完代码、装到用户目录后点一下即可，不用重启 Blender"""
    bl_idname = "meshgen.reload"
    bl_label = "重新加载插件"
    bl_options = {'REGISTER'}

    def execute(self, context):
        package = package_name()

        def _do():
            ok, err = reload_package(package)
            if ok:
                # 版本号要从**新**模块读
                new = sys.modules.get(package)
                info = getattr(new, "bl_info", {})
                ver = ".".join(str(x) for x in info.get("version", ("?",)))
                _report_popup("已重新加载", [f"网格生成器 {ver}", "新代码已生效"],
                              icon='CHECKMARK')
            else:
                _report_popup("重新加载失败", err.strip().splitlines()[-6:])
            return None                    # 只跑一次

        # 延迟到操作符返回之后再做，避免在自身执行期间注销自己
        bpy.app.timers.register(_do, first_interval=0.05)
        return {'FINISHED'}


def draw_reload(layout, compact=False):
    """面板上的一小块：版本号 + 重新加载按钮。"""
    if not compact:
        layout.label(text=f"当前版本 {loaded_version()}", icon='INFO')
    layout.operator("meshgen.reload", text="重新加载插件", icon='FILE_REFRESH')
    if LAST_RESULT:
        layout.label(text="上次重载失败，详见控制台", icon='ERROR')


class MESHGEN_AP_reload(AddonPreferences):
    """插件偏好设置里的重载入口。

    面板代码本身写坏时，N 面板可能整段消失；偏好设置这一页由 Blender 自己画，
    只要插件还被勾选就能打开，是最后的救命入口。
    """
    bl_idname = __package__

    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.label(text=f"当前版本 {loaded_version()}")
        row.operator("meshgen.reload", text="重新加载插件", icon='FILE_REFRESH')
        layout.label(text="改完插件代码、装到用户目录后点这里，新代码立即生效。",
                     icon='INFO')
        if LAST_RESULT:
            box = layout.box()
            box.label(text="上次重载失败：", icon='ERROR')
            for line in LAST_RESULT.strip().splitlines()[-8:]:
                box.label(text=line)


def register():
    bpy.utils.register_class(MESHGEN_AP_reload)
    bpy.utils.register_class(MESHGEN_OT_reload)


def unregister():
    bpy.utils.unregister_class(MESHGEN_OT_reload)
    bpy.utils.unregister_class(MESHGEN_AP_reload)
