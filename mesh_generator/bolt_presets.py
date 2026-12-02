"""螺栓的预设。只列出与默认值不同的参数；默认值见 BoltParams。"""

PRESETS = {
    'HEX': {
        'label': "六角螺栓",
        'desc': "最常见的六角头 + 全螺纹杆",
        'params': dict(head_radius=0.16, head_height=0.10, shaft_radius=0.09,
                       shaft_length=0.9, thread_length=0.75),
    },
    'MACHINE': {
        'label': "机螺钉",
        'desc': "细杆、密螺纹，用于精密装配",
        'params': dict(head_radius=0.11, head_height=0.07, shaft_radius=0.055,
                       shaft_length=0.7, thread_length=0.62,
                       thread_depth=0.006, pitch=0.055, shaft_rows=48),
    },
    'BOLT_COARSE': {
        'label': "粗牙螺栓",
        'desc': "牙距大、牙深，受力螺栓的样子",
        'params': dict(head_radius=0.20, head_height=0.13, shaft_radius=0.115,
                       shaft_length=1.1, thread_length=0.85,
                       thread_depth=0.014, pitch=0.13),
    },
    'STUD': {
        'label': "双头螺柱",
        'desc': "很长的杆、细螺纹",
        'params': dict(head_radius=0.10, head_height=0.05, shaft_radius=0.07,
                       shaft_length=1.6, thread_length=1.5,
                       thread_depth=0.008, pitch=0.07, shaft_rows=64),
    },
    'PLAIN': {
        'label': "光杆",
        'desc': "没有螺纹的圆柱销/轴",
        'params': dict(head_radius=0.13, head_height=0.08, shaft_radius=0.08,
                       shaft_length=1.0, thread_length=0.0, tip_chamfer=0.10),
    },
}
