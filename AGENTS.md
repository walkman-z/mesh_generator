# AGENTS.md — 网格生成器（Blender 5.2 插件）

## 项目目标

开发一个运行于 **Blender 5.2 LTS** 的网格生成器插件，通过参数化方式生成规律性物品的 3D 网格模型（阵列、螺旋、栅格等有明确数学规律的形体）。

## 版本控制

- 本仓库必须使用 git 管理；改动需提交，提交信息语义清晰。
- 不提交 `.blender_test/`（测试隔离目录）、`__pycache__/`、`*.blend1` 等临时产物（见 `.gitignore`）。

## Blender 环境（2026-11 实测确认）

- **基准测试可执行文件**：`D:\SOFTWEAR\blender-5.2-stock\blender.exe`（Blender 5.2.0 LTS 官方原版）。默认一律用它测试。
- 备用：`D:\SOFTWEAR\blender-5.2-install\blender.exe`（5.2.4 LTS RC）。`D:\SOFTWEAR` 下其余 blender-5.2-* 目录是 PE 定制构建，非基准环境，勿用于默认测试。
- ⚠️ `where blender` 找到的 `blender.cmd`（WindowsApps / deepseek-harness）指向**不存在的路径**（`Program Files\Blender Foundation\Blender 5.2`），不可用。
- `C:\Program Files\Blender Foundation` 下的 3.6 / 4.0 / 4.2 / 5.0 为旧版本，与本插件无关。

## 绝对红线：不得破坏用户的 Blender 配置

- 真实用户配置目录 `C:\Users\ADMIN\AppData\Roaming\Blender Foundation\Blender\5.2` 是指向 `D:\SOFTWEAR\blender-userdata-5.2` 的**符号链接**，内含重度定制的 `userpref.blend`、`startup.blend`、扩展及多个手动备份（目录中存在 `userpref.blend.broken_*` 等文件，说明配置曾损坏，用户对此高度敏感）。
- 因此：
  - **开发/测试流程中禁止**向真实用户 scripts / extensions 目录写入任何文件。用户明确要求安装或更新插件时，按下面「安装到用户的 Blender」一节办理；
  - **禁止**在开发/测试流程中保存用户偏好（`bpy.ops.wm.save_userpref`、`bpy.ops.wm.save_pref` 之类不得出现在任何脚本里）；
  - **禁止**以普通 GUI 方式带用户配置启动 Blender 做自动化验证。

## 隔离测试流程（每次自动化运行必须遵守）

实测结论：`BLENDER_USER_*` 环境变量在目录**不存在时会被静默忽略**，所以必须先建目录再设变量。

```bash
# Git Bash，在仓库根目录执行
mkdir -p .blender_test/{scripts,config,extensions}
export BLENDER_USER_SCRIPTS="D:/DEEPSEEK/网格生成器/.blender_test/scripts" \
       BLENDER_USER_CONFIG="D:/DEEPSEEK/网格生成器/.blender_test/config" \
       BLENDER_USER_EXTENSIONS="D:/DEEPSEEK/网格生成器/.blender_test/extensions"
"D:/SOFTWEAR/blender-5.2-stock/blender.exe" --background --factory-startup \
    --python-expr "import bpy; print(bpy.app.version_string)"
```

- `--background --factory-startup` 确保不读取真实 `startup.blend` / `userpref.blend`。
- 上述组合已实测：`bpy.utils.script_paths()` 输出中只剩安装目录 scripts 和 `.blender_test/scripts`，不再出现 AppData 真实路径。
- 临时安装插件做冒烟测试时，复制/链接到 `.blender_test/scripts/addons/`（或用 `--python` 加载），而不是装进用户目录。

## 安装到用户的 Blender（仅在用户明确要求安装或更新时）

2026-11-28 用户要求安装，已按下列方式装好；以后“更新已安装的插件”照此办理。

- **位置**：`D:\SOFTWEAR\blender-userdata-5.2\scripts\addons\mesh_generator\`。插件目前是传统插件（`bl_info`）形态。桌面上的三个快捷方式共用这一份配置，装一次三个都能用：「Blender 5.2」= 基准版 5.2.0，「基线版」= 5.2.4 RC，「物理版」= PE 定制版。
- **用 `python tools/install_local.py` 安装或更新**（系统 Python，不需要 Blender；`--check` 只核对已安装版本与 HEAD 是否一致）。它只新增或替换上面那一个目录：先把旧版本挪到配置目录之外再复制，任何一步失败都原样放回；工作区有未提交改动时拒绝安装。
- **不要用脚本替用户启用插件或保存偏好。**“启用”记在 `userpref.blend` 里，而三个 Blender 版本共用它，从脚本重写有丢设置的风险。让用户在自己的 Blender 里勾选，由 Blender 自己保存。
- **装完用 `tests/verify_installed.py` 验证**：隔离环境 + `PYTHONDONTWRITEBYTECODE=1`，从已安装的位置导入并把全部算子和预设跑一遍。脚本开头有防呆断言，环境不满足会直接中止。
- **核对不要只听脚本自己的报告。**安装前后用 `find <用户数据目录> -type f -printf '%T@ %s %p'` 各拍一张全目录快照再比对，期望结果是：被删 0、被改 0、新增的只有 `mesh_generator/` 下的文件，`config/` 的哈希零差异。比对时注意 Git Bash 的路径形如 `/d/...`，和 Windows 风格的 `D:/...` 拼不到一起。

## 开发约定

- 插件代码面向 Blender 5.2 的 `bpy` API。新增生成器按现有的三层做：
  - 纯数学层 `*_math.py`：不依赖 bpy；除了生成网格，还要提供“顶点数估算”，实时重建靠它拦住过高的细分；
  - 生成器模块 `*_generator.py`：添加算子（添加菜单、F9 面板）和存在物体上的参数组（N 面板实时调整）。两者的属性只定义一次（`xxx_props()`），不能各写一套；
  - 预设 `*_presets.py`。
  最后把生成器模块登记进 `panels.py` 的 `_MODULES`，N 面板就自动支持它。公共机制在 `live.py`。
- Blender 5.2 的属性组（PropertyGroup）不出现在物体的自定义属性里，`keys()` / `get()` / `in` 都查不到，`del` 也删不掉；判断“是不是本插件生成的”只能靠参数组里的标记，清除用 `property_unset()`。属性名不能以下划线开头；属性组自带 `name` 属性，不要当成参数。
- 面板只能在 Blender 窗口里看，无头模式画不出来。改了面板代码，至少要让 `tests/panel_check.py` 覆盖到新分支，并在交付时说明排版没人看过。
- 新代码优先按 Blender 4.2+ 的 extension 结构组织（`blender_manifest.toml` / `bl_ext`），保留对传统 `bl_info` addon 布局的兼容意识。目前插件仍是传统 `bl_info` 形态。
- 代码注释和文档用中文或英文均可，但不要混排同一句。
