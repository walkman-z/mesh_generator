"""纽扣的预设。只列出与默认值不同的参数；默认值见 ButtonParams。"""

PRESETS = {
    'SHIRT': {
        'label': "衬衫扣",
        'desc': "四孔、薄身、边缘圆润，最常见的衬衫扣",
        'params': dict(radius=0.25, thickness=0.045, edge_round=0.55,
                       dish_depth=0.45, holes='FOUR', hole_radius=0.030),
    },
    'COAT': {
        'label': "大衣扣",
        'desc': "大而厚、四孔，毛呢大衣的纽扣",
        'params': dict(radius=0.42, thickness=0.075, edge_round=0.65,
                       dish_depth=0.55, holes='FOUR', hole_radius=0.045,
                       hole_spacing=0.40),
    },
    'JEANS': {
        'label': "牛仔扣",
        'desc': "小而厚、两孔，铜扣的感觉",
        'params': dict(radius=0.18, thickness=0.070, edge_round=0.35,
                       dish_depth=0.20, rim_width=0.26, holes='TWO',
                       hole_radius=0.022, hole_spacing=0.30),
    },
    'BLAZER': {
        'label': "西服扣",
        'desc': "小而薄、四孔，边缘略起",
        'params': dict(radius=0.20, thickness=0.035, edge_round=0.70,
                       dish_depth=0.35, holes='FOUR', hole_radius=0.024,
                       hole_spacing=0.38),
    },
    'BLANK': {
        'label': "素面扣",
        'desc': "没有孔，只有正面凹陷，像布包扣",
        'params': dict(radius=0.28, thickness=0.055, edge_round=0.80,
                       dish_depth=0.65, holes='NONE'),
    },
}
