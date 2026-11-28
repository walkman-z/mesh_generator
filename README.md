# 网格生成器 (Mesh Generator)

Blender 5.2 参数化网格生成插件，用参数化方式生成规律性物品的 3D 网格。

生成器：

- **海螺/贝壳**：对数螺线 + 生成曲线扫掠
- **褶边裙子**：固定段数裙身 + 逐级细分、周期偏移的褶边

## 安装

### 本机（已装好）

2026-11-28 已装进本机 Blender：`D:\SOFTWEAR\blender-userdata-5.2\scripts\addons\mesh_generator\`。
桌面上的三个 Blender（基准版 / 基线版 / 物理版）共用这份配置，都能用。

启用：`编辑 > 偏好设置 > 插件`，搜索“网格生成器”，勾选。

插件代码有更新后，在仓库根目录执行（系统 Python 3，不需要 Blender）：

```bash
python tools/install_local.py          # 安装或更新到 HEAD 提交的版本
python tools/install_local.py --check  # 只核对已安装版本与 HEAD 是否一致
```

脚本只新增或替换这一个目录，不启动 Blender、不碰 `userpref.blend`，
并在安装前后对 `config/` 做哈希比对。它不会替你启用插件，启用请在 Blender 里勾选。

### 其他机器

```bash
# 仓库根目录；产物在 dist/（已加入 .gitignore）
git archive --format=zip HEAD mesh_generator -o dist/mesh_generator.zip
```

Blender 中 `Edit > Preferences > Add-ons > 右上角 ▼ > Install from Disk...`，选择
`dist/mesh_generator.zip`（5.2 会识别传统插件包；把 zip 拖进 Blender 窗口也可以），
再勾选启用 "网格生成器 (Mesh Generator)"。

> 开发调试时用隔离环境跑自动化测试（见 `AGENTS.md`），
> 不要把测试用的安装写进日常使用的 Blender 用户配置。

## 快速上手

插件没有 N 面板。入口在“添加”菜单里，参数在添加之后弹出的调整面板里。

1. 鼠标放在 3D 视图里，`Shift+A > 网格（Mesh）`，拉到菜单最下面：
   “海螺/贝壳”和“褶边裙子”。这个菜单打开后可以直接打字筛选。
   物体生成在 3D 游标处。
2. 鼠标留在 3D 视图里按 `F9`，打开参数面板（视图左下角的小面板点开也是它）。
   面板第一行是预设按钮，下面是全部参数，改哪个都会立刻重新生成。

限制：参数面板只对“刚做的这一步”有效。一旦做了别的操作（移动物体、
再加一个物体），之前那个物体的参数就调不回来了，只能重新加一个。
生成出来的是普通网格，可以直接编辑。

## 海螺/贝壳

`Shift+A > 网格（Mesh） > 海螺/贝壳`

壳尖朝上、体螺层在底、底面落在 z = 0。壳形主要由三个量决定：每圈增长率、
截面高宽比、螺环叠压率；壳体厚度比和轴向螺距默认（设为 0）由它们自动求出，
让相邻螺环既在径向上嵌合、又在竖直方向上下一圈搭在上一圈顶面，不会漏缝。
这三个量是耦合的，手动各调各的基本凑不出壳形。

| 组 | 参数 | 含义 |
| --- | --- | --- |
| 螺旋 | 基准半径 | 螺口处脊线的半径 |
| | 每圈增长率 | 每整圈半径放大的倍数；越接近 1 螺层越多、螺塔越细长 |
| | 圈数 | 螺旋圈数（尖端另多绕 3 圈用于收口） |
| 螺环 | 螺环叠压率 | 下一圈内缘压进上一圈顶面的深度；0 时螺塔最高，接近 1 为平面螺 |
| | 截面高宽比 | 截面竖直半轴与径向半轴之比；大于 1 时螺环竖长，螺塔更高 |
| | 轴向螺距 | 高度与半径之比；0 为自动 |
| | 壳体厚度比 | 截面径向半轴与脊线半径之比；0 为自动 |
| 截面 | 截面形状 | 圆形 / 椭圆 / 螺口（内侧收窄） |
| | 开口倾角 | 截面绕径向的倾角，控制螺口朝向 |
| | 每圈扭转 | 生成曲线每圈扭转角 |
| 表面 | 剖面 | 光滑 / 正弦肋（幅度、每圈条数） |
| | 封口 | 封闭螺口，得到闭合的网格 |

预设按钮（面板顶部一行）：**蝾螺 / 芋螺 / 蛾螺 / 蜗牛 / 鹦鹉螺**。

## 褶边裙子

`Shift+A > 网格（Mesh） > 褶边裙子`

裙子是一摞闭合环。裙身（腰头 + 裙体）每环顶点数固定；从缝线往下，
褶边按“级”逐级把每环顶点数翻倍，级与级之间是 2:1 过渡带。
褶边顶点沿褶边面的法向做周期偏移，大周期叠小周期。

某一周期能否落在某一环上取决于采样：环顶点数必须是周期数的整数倍，
且每周期至少 2 个顶点。所以小周期在第一级环上是隔点交错的锯齿，
到第二级才成为完整的余弦波。周期数会自动吸附到“基础段数 × 2”的约数上。

| 组 | 参数 | 含义 |
| --- | --- | --- |
| 裙身 | 腰围半径 / 裙摆半径 / 裙长 / 腰头高度 | 基本尺寸，腰头高度为 0 时不做腰头 |
| | 裙摆曲线 | 1 = 直筒 A 字，越大下摆越向外张开 |
| | 裙身行数 / 基础段数 | 基础段数是裙身每圈顶点数，褶边从它的 2 倍起翻倍 |
| 褶边 | 褶边宽度 | 缝线到自由边的布料宽度 |
| | 缝线处 / 自由边外张角 | 与竖直下垂方向的夹角，90 为水平向外 |
| | 细分级数 / 每级行数 | 顶点数翻倍的次数；每次翻倍占一行 |
| | 行距偏向缝线 | 大于 1 时缝线一侧的行更密 |
| | 过渡带 | 三角 + 四边（默认），或全四边（基础段数须为偶数） |
| 波浪 | 大周期数 / 大波幅度 | 大波一圈的数量与自由边处的幅度 |
| | 大波增长指数 | 幅度从缝线到自由边的增长曲线，越小越靠缝线就有起伏 |
| | 小周期数 / 小波幅度 | 细齿一圈的数量与幅度；周期数为 0 时不加小周期 |
| | 小波缝线保留 | 小波在缝线处的幅度占自由边幅度的比例 |
| | 随机起伏 / 随机种子 | 每个波的幅度随机加减，0 为严格周期 |
| 层数 | 褶边层数 | 1 或 2；第二层宽度倍数、相位偏移 |

预设按钮：**单层褶边 / 双层褶边 / 大波浪 / 密褶**。

第二层褶边挂在同一缝线内侧，是与裙身不相连的独立曲面。

## 测试

```bash
# Git Bash，仓库根目录；隔离变量缺一不可，目录要先建（见 AGENTS.md）
mkdir -p .blender_test/scripts .blender_test/config .blender_test/extensions
export BLENDER_USER_SCRIPTS="D:/DEEPSEEK/网格生成器/.blender_test/scripts" \
       BLENDER_USER_CONFIG="D:/DEEPSEEK/网格生成器/.blender_test/config" \
       BLENDER_USER_EXTENSIONS="D:/DEEPSEEK/网格生成器/.blender_test/extensions"
BLENDER="D:/SOFTWEAR/blender-5.2-stock/blender.exe"
run() { "$BLENDER" --background --factory-startup --python "$@"; }

run tests/icon_check.py         # 面板里用到的图标名都存在（无头模式不画面板，只能扫源码）
run tests/panel_check.py        # 面板 draw() 各分支：属性名、算子名、图标、预设按钮、条件显示
run tests/smoke_test.py          # 海螺：自动贴合公式、不漏缝不变量、朝向、拓扑、预设
run tests/geometry_check.py      # 海螺：法线朝向、流形边、尖端收口
run tests/skirt_smoke_test.py    # 裙子：过渡带拓扑、朝向一致性、边界边、采样规则
run tests/render_preview.py      # 海螺预览图 -> renders/shell_*.png
run tests/render_skirt.py        # 裙子预览图 -> renders/skirt_*.png
run tests/render_shell_grid.py   # 调参对比图（海螺预设一览）
run tests/render_skirt_grid.py   # 调参对比图（裙子，改脚本里的 VARIANTS）
```

预览图要亲眼看过才算数。拓扑和计数类的测试发现不了“不像海螺”这种问题，
上面两个生成器的默认值都吃过这个亏。

## 结构

```
mesh_generator/
  __init__.py          # 注册入口（bl_info）
  shell_math.py        # 海螺数学层：对数螺线、螺环自动贴合（不依赖 bpy）
  shell_generator.py   # 海螺算子与属性
  presets.py           # 5 个贝壳预设
  ruffle_math.py       # 褶边裙子数学层：环堆叠、2:1 过渡带、周期偏移（不依赖 bpy）
  skirt_generator.py   # 褶边裙子算子与属性
  skirt_presets.py     # 4 个褶边预设
  ui.py                # Add > Mesh 菜单挂载
tests/
  smoke_test.py        geometry_check.py      skirt_smoke_test.py
  render_preview.py    render_skirt.py        run_tests.sh
  render_utils.py      render_shell_grid.py   render_skirt_grid.py
  icon_check.py        panel_check.py         verify_installed.py
  pixel_check.py
tools/
  install_local.py     # 装进本机 Blender 的用户目录，只新增或替换 mesh_generator
```

数学模型：

- 海螺：Fowler/Meinhardt/Prusinkiewicz《The Algorithmic Beauty of Seashells》。
  脊线是纯对数螺线 `R(u) = a·g^u`（u 以圈计，螺口在 u = 0），高度与半径成正比；
  生成曲线在过轴线的平面内沿脊线扫掠。
- 裙子：`P(u, v) = S(u) + 轮廓(v) + N̂ · Σ A_i(v)·cos(2π·N_i·u + φ_i)`，
  `u` 为环向参数，`v` 从缝线 0 到自由边 1，`N̂` 为褶边面法向。
