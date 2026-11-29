"""蝴蝶结的预设：一键套用参数组合。

只列出与默认值不同的参数；默认值见 BowParams。
"""

PRESETS = {
    'CLASSIC': {
        'label': "经典结",
        'desc': "双环 + 中心结 + 两条燕尾垂带，最常见的礼物结",
        'params': dict(loop_length=1.0, loop_width=0.55, loop_lift=0.12,
                       tail_length=0.9, tail_swallow=0.5),
    },
    'PUFFY': {
        'label': "饱满结",
        'desc': "环短而圆、缎带宽厚，像塞了棉的布结",
        'params': dict(loop_length=0.75, loop_width=0.68, loop_lift=0.22,
                       ribbon_width=0.34, ribbon_thickness=0.12, ribbon_round=0.8,
                       tail_length=0.55, tail_flare=1.2, tail_swallow=0.0),
    },
    'RIBBON': {
        'label': "细飘带",
        'desc': "窄缎带、环小、垂带长，适合做装饰飘带",
        'params': dict(loop_length=0.7, loop_width=0.42, loop_lift=0.05,
                       ribbon_width=0.13, ribbon_thickness=0.02,
                       tail_length=1.8, tail_width=0.13, tail_flare=0.9,
                       tail_swallow=0.7, tail_curls=40.0,
                       knot_width=0.16, knot_height=0.18, knot_depth=0.15),
    },
}
