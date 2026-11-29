"""宝石的预设：一键套用真实切割的参数组合。

只列出与默认值不同的参数；默认值见 GemParams。

角度参考真实切割的标准值（GIA 常见范围）：
- 圆形明亮式：冠部角 33~36°，亭部角 40.5~41.5°，台面 53~58%，尖底
- 祖母绿式、阿斯切：**平底**，台面大、冠部矮（阶梯切割不是尖底）
- 蛋面（素面）：**无台面、圆拱顶 + 平底**，欧泊/绿松石/翡翠的打磨方式
- 玫瑰式：顶部隆起多面拱、底部平坦
"""

PRESETS = {
    'BRILLIANT': {
        'label': "圆形明亮式",
        'desc': "最经典的钻石切割：平顶台面、8 主刻面、尖底",
        'params': dict(shape='ROUND', sides=8, crown_style='TABLE',
                       table_size=0.55, crown_angle=34.0, crown_facets=2,
                       pavilion_style='POINTED',
                       pavilion_angle=41.0, pavilion_facets=2,
                       girdle_height=0.03, culet_size=0.02),
    },
    'PRINCESS': {
        'label': "公主方",
        'desc': "方形轮廓、尖底、亭部更深，常见于钻戒",
        'params': dict(shape='SQUARE', sides=8, crown_style='TABLE',
                       table_size=0.6, crown_angle=32.0, crown_facets=1,
                       pavilion_style='POINTED',
                       pavilion_angle=43.0, pavilion_facets=2,
                       girdle_height=0.02),
    },
    'EMERALD': {
        'label': "祖母绿式",
        'desc': "八角轮廓、大台面、平底——阶梯切割的典型结构",
        'params': dict(shape='OCTAGON', sides=8, crown_style='TABLE',
                       table_size=0.72, crown_angle=26.0, crown_facets=1,
                       pavilion_style='FLAT',
                       pavilion_angle=44.0, pavilion_facets=2,
                       girdle_height=0.04, culet_size=0.05),
    },
    'ASSCHER': {
        'label': "阿斯切",
        'desc': "方形阶梯切割：台面很大、平底，现代钻戒常见",
        'params': dict(shape='SQUARE', sides=8, crown_style='TABLE',
                       table_size=0.78, crown_angle=24.0, crown_facets=1,
                       pavilion_style='FLAT',
                       pavilion_angle=46.0, pavilion_facets=2,
                       girdle_height=0.04, culet_size=0.05),
    },
    'OVAL': {
        'label': "椭圆",
        'desc': "拉长的椭圆轮廓、尖底，显大",
        'params': dict(shape='OVAL', sides=10, crown_style='TABLE',
                       table_size=0.58, crown_angle=33.0, crown_facets=2,
                       pavilion_style='POINTED',
                       pavilion_angle=41.0, pavilion_facets=2,
                       girdle_height=0.03, culet_size=0.02),
    },
    'CABOCHON': {
        'label': "蛋面",
        'desc': "圆滑拱顶 + 平底，没有刻面——欧泊、绿松石、翡翠的打磨方式",
        'params': dict(shape='OVAL', sides=12, crown_style='DOME',
                       crown_height=0.5, crown_facets=4,
                       pavilion_style='FLAT', pavilion_depth=0.06,
                       pavilion_facets=1, girdle_height=0.02),
    },
    'ROSE': {
        'label': "玫瑰式",
        'desc': "复古玫瑰切割：顶部隆起成多面拱、台面很小、平底",
        'params': dict(shape='ROUND', sides=6, crown_style='TABLE',
                       table_size=0.1, crown_height=0.45, crown_facets=3,
                       girdle_height=0.02,
                       pavilion_style='FLAT', pavilion_depth=0.03,
                       pavilion_facets=1),
    },
}
