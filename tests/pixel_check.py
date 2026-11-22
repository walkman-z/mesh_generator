"""渲染图像素统计降级验证：抓空图/全黑/取景失败/主体缺失。

不依赖视觉模型，用 PIL 做客观统计：
- 非背景像素占比（物体在画面中的覆盖）
- 亮度分布（全黑/全白检测）
- 非背景区域的空间分布（单侧贴边=取景失衡）

用法：python tests/pixel_check.py  (需 Pillow)
"""
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("NEED_PILLOW")
    sys.exit(2)

REN = Path(r"D:\DEEPSEEK\网格生成器\renders")
FILES = sorted(REN.glob("shell_*.png"))
assert FILES, "renders/ 下没有 PNG"


def stats(path):
    im = Image.open(path).convert("L")
    w, h = im.size
    px = im.load()
    vals = [px[x, y] for y in range(0, h, 4) for x in range(0, w, 4)]
    n = len(vals)
    # Workbench 背景通常接近纯白或纯灰；前景物体应明显更暗
    bg = max(set(vals), key=vals.count)  # 众数近似背景亮度
    fg = [v for v in vals if abs(v - bg) > 25]
    ratio = len(fg) / n
    dark = sum(1 for v in vals if v < 20) / n
    # 前景列分布：左右半边应都有前景，否则取景偏移
    cols_l = cols_r = 0
    total_l = total_r = 0
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            if abs(px[x, y] - bg) > 25:
                if x < w / 2:
                    cols_l += 1
                else:
                    cols_r += 1
            if x < w / 2:
                total_l += 1
            else:
                total_r += 1
    fl = cols_l / max(total_l, 1)
    fr = cols_r / max(total_r, 1)
    return ratio, dark, fl, fr


failed = []
for f in FILES:
    ratio, dark, fl, fr = stats(f)
    name = f.name
    issues = []
    if not (0.02 <= ratio <= 0.95):
        issues.append(f"前景占比异常 {ratio:.2%}")
    if dark > 0.5:
        issues.append(f"过暗 {dark:.2%}")
    if fl < 0.005 and fr > 0.05:
        issues.append("主体只在右半边")
    if fr < 0.005 and fl > 0.05:
        issues.append("主体只在左半边")
    status = "OK" if not issues else "FAIL: " + "; ".join(issues)
    print(f"{name}: fg={ratio:.1%} dark={dark:.1%} left={fl:.1%} right={fr:.1%} -> {status}")
    if issues:
        failed.append(name)

print("PIXEL_FAIL: " + ", ".join(failed) if failed else "PIXEL_OK")
sys.exit(1 if failed else 0)
