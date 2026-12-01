"""折扇的预设：一键套用参数组合。

只列出与默认值不同的参数；默认值见 FanParams。
"""

PRESETS = {
    'JAPAN': {
        'label': "日式折扇",
        'desc': "半展开、折裥明显、扇骨细长",
        'params': dict(angle=140.0, ribs=18, pleat_depth=0.035, edge_curve=0.35),
    },
    'FULL': {
        'label': "全展开",
        'desc': "接近半圆的大扇面",
        'params': dict(angle=180.0, ribs=24, pleat_depth=0.03, edge_curve=0.6),
    },
    'SMALL': {
        'label': "小团扇",
        'desc': "窄角、扇面短，像手持小扇",
        'params': dict(angle=100.0, outer_radius=0.75, ribs=12,
                       pleat_depth=0.025, inner_radius=0.3),
    },
    'FLAT': {
        'label': "平扇面",
        'desc': "无折裥的平滑扇面（像羽扇）",
        'params': dict(angle=160.0, ribs=16, pleat_depth=0.0, edge_curve=1.0),
    },
}
