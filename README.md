# 网格生成器 (Mesh Generator)

Blender 5.2 参数化网格生成插件。目标是参数化生成规律性物品的 3D 网格，
首个生成器：**海螺/贝壳**。

## 安装

### 方式一：开发模式（推荐，改代码即时生效）

1. Blender `Edit > Preferences > Add-ons > Install...`
2. 选择本仓库的 `mesh_generator/` 目录（或将其 zip 后选择 zip）。
3. 勾选启用 "网格生成器 (Mesh Generator)"。

> 开发调试时建议用隔离环境跑自动化测试，见 `AGENTS.md` 的隔离流程，
> 不要污染日常使用的 Blender 用户配置。

### 方式二：临时加载

```bash
blender --background --factory-startup --python-expr "import sys; sys.path.insert(0, r'D:\DEEPSEEK\网格生成器'); import mesh_generator; mesh_generator.register(); ..."
```

## 使用

`View3D > Add > Mesh > 海螺/贝壳`

参数面板分组：

| 参数 | 含义 |
| --- | --- |
| 基准半径 | 螺线初始（尖端）尺度 |
| 每圈增长率 | 每整圈半径放大倍数，控制贝壳张开速度 |
| 圈数 | 螺旋圈数 |
| 轴向螺距 | 高度增长系数（相邻圈重叠程度） |
| 壳体厚度比 | 截面半径/脊线半径；过大相邻圈相交 |
| 截面形状 | 圆形 / 椭圆 / 螺口（内侧收窄） |
| 开口倾角 | 截面绕径向倾角，控制螺口朝向 |
| 每圈扭转 | 生成曲线每圈扭转角 |
| 剖面 | 光滑 / 正弦肋（幅度、每圈条数） |
| 封口 | 封闭螺口（实体化） |

预设按钮（面板顶部一行）：**蝾螺 / 芋螺 / 蛾螺 / 蜗牛**，一键套用典型参数。

## 测试

```bash
# Git Bash，仓库根目录；Blender 路径见 AGENTS.md
mkdir -p .blender_test/scripts
export BLENDER_USER_SCRIPTS="D:/DEEPSEEK/网格生成器/.blender_test/scripts" \
       BLENDER_USER_CONFIG="D:/DEEPSEEK/网格生成器/.blender_test/config" \
       BLENDER_USER_EXTENSIONS="D:/DEEPSEEK/网格生成器/.blender_test/extensions"
BLENDER="D:/SOFTWEAR/blender-5.2-stock/blender.exe"

"$BLENDER" --background --factory-startup --python tests/smoke_test.py      # 冒烟 + 拓扑
"$BLENDER" --background --factory-startup --python tests/geometry_check.py   # 法线/流形/尖端
"$BLENDER" --background --factory-startup --python tests/render_preview.py  # 渲染预览图
```

## 结构

```
mesh_generator/
  __init__.py          # 注册入口（bl_info）
  shell_math.py        # 数学层：对数螺线 + 生成曲线扫掠（不依赖 bpy）
  shell_generator.py   # 算子与属性、预设面板 draw
  presets.py           # 4 个典型贝壳预设
  ui.py                # Add > Mesh 菜单挂载
tests/
  smoke_test.py        # 注册/拓扑/NaN/极端参数
  geometry_check.py    # 法线朝向、流形边、尖端收口
  render_preview.py    # Workbench 渲染 PNG 预览
```

数学模型：Fowler/Meinhardt/Prusinkiewicz《The Algorithmic Beauty of Seashells》
——对数螺脊线 `R(θ)=a(e^{bθ}−1)`，沿脊线在过轴线平面内扫掠生成曲线。
