# 网格生成器 (Mesh Generator)

Blender 5.2 参数化网格生成插件，用参数化方式生成规律性物品的 3D 网格。

生成器：

- **海螺/贝壳**：对数螺线 + 生成曲线扫掠
- **褶边裙子**：固定段数裙身 + 逐级细分、周期偏移的褶边

## 安装

```bash
# 仓库根目录；产物在 dist/（已加入 .gitignore）
git archive --format=zip HEAD mesh_generator -o dist/mesh_generator.zip
```

Blender 中 `Edit > Preferences > Add-ons > 右上角 ▼ > Install from Disk...`，
选择 `dist/mesh_generator.zip`，再勾选启用 "网格生成器 (Mesh Generator)"。

> 开发调试时用隔离环境跑自动化测试（见 `AGENTS.md`），
> 不要把测试用的安装写进日常使用的 Blender 用户配置。

## 海螺/贝壳

`View3D > Add > Mesh > 海螺/贝壳`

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

预设按钮（面板顶部一行）：**蝾螺 / 芋螺 / 蛾螺 / 蜗牛**。

## 褶边裙子

`View3D > Add > Mesh > 褶边裙子`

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

run tests/smoke_test.py          # 海螺：注册/拓扑/NaN/极端参数
run tests/geometry_check.py      # 海螺：法线朝向、流形边、尖端收口
run tests/skirt_smoke_test.py    # 裙子：过渡带拓扑、朝向一致性、边界边、采样规则
run tests/render_preview.py      # 海螺预览图 -> renders/shell_*.png
run tests/render_skirt.py        # 裙子预览图 -> renders/skirt_*.png
run tests/render_skirt_grid.py   # 调参对比图（改脚本里的 VARIANTS）
```

## 结构

```
mesh_generator/
  __init__.py          # 注册入口（bl_info）
  shell_math.py        # 海螺数学层（不依赖 bpy）
  shell_generator.py   # 海螺算子与属性
  presets.py           # 4 个贝壳预设
  ruffle_math.py       # 褶边裙子数学层：环堆叠、2:1 过渡带、周期偏移（不依赖 bpy）
  skirt_generator.py   # 褶边裙子算子与属性
  skirt_presets.py     # 4 个褶边预设
  ui.py                # Add > Mesh 菜单挂载
tests/
  smoke_test.py        geometry_check.py      render_preview.py
  skirt_smoke_test.py  render_skirt.py        render_skirt_grid.py
  skirt_render_utils.py                       pixel_check.py
```

数学模型：

- 海螺：Fowler/Meinhardt/Prusinkiewicz《The Algorithmic Beauty of Seashells》，
  对数螺脊线 `R(θ)=a(e^{bθ}−1)`，沿脊线在过轴线平面内扫掠生成曲线。
- 裙子：`P(u, v) = S(u) + 轮廓(v) + N̂ · Σ A_i(v)·cos(2π·N_i·u + φ_i)`，
  `u` 为环向参数，`v` 从缝线 0 到自由边 1，`N̂` 为褶边面法向。
