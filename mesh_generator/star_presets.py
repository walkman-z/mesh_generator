"""多角星的预设：一键套用参数组合。

只列出与默认值不同的参数；默认值见 StarParams。
"""

PRESETS = {
    'FIVE': {
        'label': "五角星",
        'desc': "经典五角星，带倒角的装饰片",
        'params': dict(points=5, inner_ratio=0.42, depth=0.22, bevel=0.18),
    },
    'FLAT': {
        'label': "薄片",
        'desc': "很薄的多角星片，适合贴花、徽章底片",
        'params': dict(points=6, inner_ratio=0.5, depth=0.04, bevel=0.3),
    },
    'SPIKY': {
        'label': "尖角星",
        'desc': "角多而尖，内角半径很小",
        'params': dict(points=12, inner_ratio=0.25, depth=0.16, bevel=0.12,
                       bevel_segments=1),
    },
    'BADGE': {
        'label': "立体徽章",
        'desc': "厚实、角尖抬起，像压制的金属徽章",
        'params': dict(points=5, inner_ratio=0.45, depth=0.4, bevel=0.45,
                       bevel_segments=3, point_lift=0.18, center_bulge=0.22),
    },
}
