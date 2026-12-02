"""齿轮的预设。只列出与默认值不同的参数；默认值见 GearParams。"""

PRESETS = {
    'STANDARD': {
        'label': "标准直齿",
        'desc': "20 齿、中心孔，最通用的直齿轮",
        'params': dict(teeth=20, module=0.06, pressure_angle=20.0,
                       bore_radius=0.10),
    },
    'FINE': {
        'label': "细齿",
        'desc': "齿多而小，适合模型里的微型传动",
        'params': dict(teeth=40, module=0.03, pressure_angle=20.0,
                       bore_radius=0.08, thickness=0.05),
    },
    'SPROCKET': {
        'label': "链轮",
        'desc': "齿少而粗，像链条用的轮子",
        'params': dict(teeth=12, module=0.08, pressure_angle=28.0,
                       bore_radius=0.12, thickness=0.10, tip_chamfer=0.35),
    },
    'BIG_BORE': {
        'label': "大轴孔",
        'desc': "中心孔较大，适合套在粗轴上",
        'params': dict(teeth=24, module=0.055, bore_radius=0.22,
                       thickness=0.07),
    },
    'SOLID': {
        'label': "实心盘",
        'desc': "无中心孔，像装饰性的齿轮徽章",
        'params': dict(teeth=16, module=0.07, bore_radius=0.0,
                       thickness=0.09, tip_chamfer=0.30),
    },
}
