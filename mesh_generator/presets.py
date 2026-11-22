"""典型贝壳预设：一键套用参数组合。

预设值参考真实贝壳形态（蝾螺/Turbo、芋螺/Conus、蛾螺/Whelk、
蜗牛/Helix）目测特征调校，非精确物种复刻。
"""

PRESETS = {
    'TURBO': {
        'label': "蝾螺 (Turbo)",
        'desc': "圆球状厚壳，螺层圆凸",
        'params': dict(
            a=1.0, growth=1.75, n_turns=4.0, pitch=0.30,
            whorl_ratio=0.55, shape='APERTURE', ellipse_ratio=0.80,
            aperture_pinch=0.18, tilt_deg=10.0,
            profile='RIBBED', rib_amplitude=0.07, rib_count=7,
        ),
    },
    'CONUS': {
        'label': "芋螺 (Conus)",
        'desc': "纺锤形尖锥，螺层多而扁",
        'params': dict(
            a=1.0, growth=1.45, n_turns=7.5, pitch=0.50,
            whorl_ratio=0.50, shape='ELLIPSE', ellipse_ratio=0.55,
            tilt_deg=6.0,
            profile='RIBBED', rib_amplitude=0.03, rib_count=16,
        ),
    },
    'WHELK': {
        'label': "蛾螺 (Whelk)",
        'desc': "纺锤形，有明显纵肋",
        'params': dict(
            a=1.0, growth=1.85, n_turns=6.0, pitch=0.42,
            whorl_ratio=0.45, shape='APERTURE', ellipse_ratio=0.65,
            aperture_pinch=0.30, tilt_deg=14.0,
            profile='RIBBED', rib_amplitude=0.11, rib_count=11,
        ),
    },
    'SNAIL': {
        'label': "蜗牛 (Helix)",
        'desc': "低矮圆盘状，开口大而倾",
        'params': dict(
            a=1.0, growth=1.6, n_turns=4.5, pitch=0.26,
            whorl_ratio=0.72, shape='APERTURE', ellipse_ratio=0.85,
            aperture_pinch=0.12, tilt_deg=22.0,
            profile='SMOOTH',
        ),
    },
}
