"""宝石的预设：一键套用真实切割的参数组合。

只列出与默认值不同的参数；默认值见 GemParams。

角度参考真实切割的标准值（GIA 常见范围）：
- 圆形明亮式：冠部角 33~36°，亭部角 40.5~41.5°，台面 53~58%
- 祖母绿式：台面更大、刻面圈数更少，冠部更矮
- 公主方：方形轮廓，亭部更深
"""

PRESETS = {
    'BRILLIANT': {
        'label': "圆形明亮式",
        'desc': "最经典的钻石切割：8 主刻面、标准冠部与亭部角",
        'params': dict(shape='ROUND', sides=8, table_size=0.55,
                       crown_angle=34.0, crown_facets=2,
                       pavilion_angle=41.0, pavilion_facets=2,
                       girdle_height=0.03),
    },
    'PRINCESS': {
        'label': "公主方",
        'desc': "方形轮廓、亭部更深，常见于钻戒",
        'params': dict(shape='SQUARE', sides=8, table_size=0.6,
                       crown_angle=32.0, crown_facets=1,
                       pavilion_angle=43.0, pavilion_facets=2,
                       girdle_height=0.02, pavilion_depth=0.0),
    },
    'EMERALD': {
        'label': "祖母绿式",
        'desc': "八角轮廓、台面大、冠部矮，长方形阶梯切割的基础",
        'params': dict(shape='OCTAGON', sides=8, table_size=0.7,
                       crown_angle=26.0, crown_facets=1,
                       pavilion_angle=44.0, pavilion_facets=2,
                       girdle_height=0.04),
    },
    'OVAL': {
        'label': "椭圆",
        'desc': "拉长的椭圆轮廓，显大",
        'params': dict(shape='OVAL', sides=10, table_size=0.58,
                       crown_angle=33.0, crown_facets=2,
                       pavilion_angle=41.0, pavilion_facets=2,
                       girdle_height=0.03),
    },
    'ROSE': {
        'label': "玫瑰式",
        'desc': "复古玫瑰切割：顶部隆起成多面拱、台面很小、底部平坦",
        'params': dict(shape='ROUND', sides=6, table_size=0.1,
                       crown_height=0.45, crown_facets=3,
                       girdle_height=0.02,
                       pavilion_depth=0.01, pavilion_facets=1),
    },
}
