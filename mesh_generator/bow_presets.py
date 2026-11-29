"""蝴蝶结的预设：一键套用参数组合。

只列出与默认值不同的参数；默认值见 BowParams。
"""

PRESETS = {
    'CLASSIC': {
        'label': "经典结",
        'desc': "最常见的装饰蝴蝶结：扁环、小方结、短燕尾飘带",
        'params': dict(loop_length=0.85, loop_width=0.50, loop_round=0.62, loop_neck=0.30,
                       thickness=0.045, crown=0.35,
                       tail_length=0.45, tail_spread=26.0, tail_notch=0.45),
    },
    'SOFT': {
        'label': "软萌结",
        'desc': "环更圆更胖、布面厚实，适合发饰",
        'params': dict(loop_length=0.68, loop_width=0.72, loop_round=0.85,
                       loop_neck=0.2, loop_lift=0.2, loop_curl=0.3,
                       thickness=0.08, crown=0.8,
                       tail_length=0.3, tail_width=0.3, tail_spread=38.0,
                       tail_notch=0.2, knot_width=0.26, knot_height=0.28),
    },
    'SHARP': {
        'label': "利落结",
        'desc': "环细长、外张明显，适合领口、制服装饰",
        'params': dict(loop_length=1.05, loop_width=0.45, loop_round=0.4,
                       loop_spread=20.0, loop_neck=0.08, loop_lift=0.1,
                       loop_curl=0.12, thickness=0.035, crown=0.2,
                       tail_length=0.6, tail_width=0.22, tail_spread=16.0,
                       tail_notch=0.6, knot_width=0.2, knot_height=0.22),
    },
    'BLOOM': {
        'label': "小花结",
        'desc': "很小的蝴蝶结，用在蝴蝶结堆、裙边点缀",
        'params': dict(loop_length=0.45, loop_width=0.42, loop_round=0.75,
                       loop_neck=0.18, loop_lift=0.1, loop_curl=0.25,
                       thickness=0.05, crown=0.6,
                       tail_length=0.22, tail_width=0.16, tail_spread=30.0,
                       tail_notch=0.3, knot_width=0.14, knot_height=0.16,
                       knot_depth=0.14, segments=24, rings=3),
    },
}
