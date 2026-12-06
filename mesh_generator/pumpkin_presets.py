"""南瓜的预设。只列出与默认值不同的参数；默认值见 PumpkinParams。"""

PRESETS = {
    'CLASSIC': {
        'label': "经典南瓜",
        'desc': "中等瓣数、饱满的瓜形，最常见的南瓜灯原料",
        'params': dict(radius=1.0, height=1.35, lobes=10, lobe_depth=0.16,
                       top_dip=0.30, belly=0.55),
    },
    'JACK': {
        'label': "南瓜灯",
        'desc': "矮胖、瓣深、顶坑明显，刻灯用的那种",
        'params': dict(radius=1.15, height=1.25, lobes=8, lobe_depth=0.26,
                       top_dip=0.42, bottom_dip=0.16, belly=0.40,
                       stem_radius=0.085, stem_length=0.36, stem_bend=0.10),
    },
    'TALL': {
        'label': "长南瓜",
        'desc': "高瘦的品种，瓣浅",
        'params': dict(radius=0.72, height=1.55, lobes=12, lobe_depth=0.10,
                       top_dip=0.22, belly=0.72, stem_length=0.55),
    },
    'SQUASH': {
        'label': "扁圆瓜",
        'desc': "扁而宽，像装饰用的观赏瓜",
        'params': dict(radius=1.25, height=0.78, lobes=14, lobe_depth=0.20,
                       top_dip=0.34, bottom_dip=0.20, belly=0.30,
                       stem_length=0.26, stem_bend=0.26),
    },
    'TWISTED': {
        'label': "扭瓣瓜",
        'desc': "瓣从底到顶扭转，装饰感强",
        'params': dict(radius=0.95, height=1.20, lobes=9, lobe_depth=0.22,
                       lobe_twist=42.0, top_dip=0.28, belly=0.62,
                       stem_bend=0.30),
    },
    'NO_STEM': {
        'label': "无蒂",
        'desc': "去掉瓜蒂，方便自己接一根或做切面",
        'params': dict(radius=1.0, height=1.30, lobes=10, lobe_depth=0.18,
                       show_stem=False),
    },
}
