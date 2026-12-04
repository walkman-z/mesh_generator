"""眼镜的预设。只列出与默认值不同的参数；默认值见 GlassesParams。"""

PRESETS = {
    'ROUND': {
        'label': "圆框",
        'desc': "经典的圆框眼镜，镜片接近正圆",
        'params': dict(lens_shape='ROUND', lens_radius=0.30,
                       lens_width=1.0, lens_height=1.0, bridge_gap=0.10),
    },
    'AVIATOR': {
        'label': "飞行员",
        'desc': "下沿收窄的椭圆镜片，金属细框的感觉",
        'params': dict(lens_shape='OVAL', lens_radius=0.30,
                       lens_width=1.25, lens_height=1.05, bridge_gap=0.08,
                       rim_width=0.018, rim_thickness=0.014,
                       temple_thickness=0.014, temple_drop=0.46),
    },
    'SQUARE': {
        'label': "方框",
        'desc': "偏方形的镜框，棱角被磨圆",
        'params': dict(lens_shape='SQUARE', lens_radius=0.31,
                       lens_width=1.0, lens_height=0.92, bridge_gap=0.09,
                       rim_width=0.034),
    },
    'BROWLINE': {
        'label': "半框",
        'desc': "上框较粗、镜片更大的复古半框感",
        'params': dict(lens_shape='SQUARE', lens_radius=0.34,
                       lens_width=1.05, lens_height=0.88, bridge_gap=0.10,
                       rim_width=0.042, rim_thickness=0.032,
                       bridge_lift=0.03),
    },
    'SMALL': {
        'label': "小圆框",
        'desc': "复古小圆镜，镜片很小",
        'params': dict(lens_shape='ROUND', lens_radius=0.22,
                       lens_width=1.0, lens_height=1.0, bridge_gap=0.08,
                       rim_width=0.022, temple_thickness=0.016),
    },
    'SUNGLASS': {
        'label': "太阳镜",
        'desc': "大镜片、粗框，镜腿向后平伸",
        'params': dict(lens_shape='OVAL', lens_radius=0.34,
                       lens_width=1.15, lens_height=0.95, bridge_gap=0.07,
                       rim_width=0.040, rim_thickness=0.034,
                       temple_thickness=0.026, temple_drop=0.22),
    },
}
