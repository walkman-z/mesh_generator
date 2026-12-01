"""雨伞的预设：一键套用参数组合。

只列出与默认值不同的参数；默认值见 UmbrellaParams。
"""

PRESETS = {
    'CLASSIC': {
        'label': "经典雨伞",
        'desc': "8 骨、拱面饱满、带弯钩手柄",
        'params': dict(ribs=8, canopy_height=0.45, sag=0.35, scallop=0.5,
                       hook=0.18, show_ribs=True),
    },
    'COMPACT': {
        'label': "折叠伞",
        'desc': "伞面更扁、骨更多，收起时的样子更接近",
        'params': dict(ribs=10, canopy_height=0.32, canopy_radius=0.9,
                       sag=0.4, scallop=0.6, hook=0.0, shaft_length=1.1),
    },
    'PARASOL': {
        'label': "遮阳伞",
        'desc': "大伞面、浅拱、伞缘波浪明显",
        'params': dict(canopy_radius=1.35, canopy_height=0.28, ribs=12,
                       sag=0.2, scallop=0.85, hook=0.22, shaft_length=2.0,
                       show_ribs=True),
    },
    'SIMPLE': {
        'label': "素面伞",
        'desc': "不带骨架的干净伞面，适合再手动加工",
        'params': dict(ribs=8, sag=0.3, scallop=0.45, show_ribs=False, hook=0.0),
    },
}
