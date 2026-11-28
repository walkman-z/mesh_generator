"""典型贝壳预设：一键套用参数组合。

预设值参考真实贝壳的形态目测调校，不是精确的物种复刻。
厚度比与螺距一律自动求出（设为 0），壳形主要由三个量决定：
每圈增长率、截面高宽比、螺环叠压率。
"""

PRESETS = {
    'TURBO': {
        'label': "蝾螺",
        'desc': "矮螺塔，体螺层大，带肋",
        'params': dict(
            growth=1.32, n_turns=6.5, ellipse_ratio=2.1, whorl_overlap=0.22,
            tilt_deg=10.0,
            profile='RIBBED', rib_amplitude=0.05, rib_count=9,
        ),
    },
    'CONUS': {
        'label': "芋螺",
        'desc': "高螺塔，光滑的尖锥",
        'params': dict(
            growth=1.22, n_turns=8.0, ellipse_ratio=2.6, whorl_overlap=0.12,
            tilt_deg=6.0,
            profile='SMOOTH',
        ),
    },
    'WHELK': {
        'label': "蛾螺",
        'desc': "螺塔较高，纵肋明显",
        'params': dict(
            growth=1.27, n_turns=7.0, ellipse_ratio=2.3, whorl_overlap=0.16,
            tilt_deg=9.0,
            profile='RIBBED', rib_amplitude=0.08, rib_count=12,
        ),
    },
    'SNAIL': {
        'label': "蜗牛",
        'desc': "圆球状，体螺层大而螺塔低",
        'params': dict(
            growth=1.80, n_turns=5.5, ellipse_ratio=1.5, whorl_overlap=0.45,
            tilt_deg=15.0,
            profile='SMOOTH',
        ),
    },
    'NAUTILUS': {
        'label': "鹦鹉螺",
        'desc': "平面对数螺线",
        'params': dict(
            growth=2.3, n_turns=3.2, ellipse_ratio=1.0, whorl_overlap=0.93,
            tilt_deg=0.0,
            shape='CIRCLE',
            profile='SMOOTH',
        ),
    },
}
