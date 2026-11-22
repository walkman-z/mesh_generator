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
  - **禁止**向真实用户 scripts / extensions 目录安装或写入任何文件；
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

## 开发约定

- 插件代码面向 Blender 5.2 的 `bpy` API；新增生成器应做成独立、可注册的算子（`bpy.types.Operator` + 面板属性），参数通过 UI 面板暴露。
- 新代码优先按 Blender 4.2+ 的 extension 结构组织（`blender_manifest.toml` / `bl_ext`），保留对传统 `bl_info` addon 布局的兼容意识。
- 代码注释和文档用中文或英文均可，但不要混排同一句。
