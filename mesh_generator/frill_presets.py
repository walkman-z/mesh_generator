"""边界褶边的预设：一键套用参数组合。

只列出与默认值不同的参数；默认值见 FrillParams。
"""

PRESETS = {
    'SOFT': {
        'label': "大波浪",
        'desc': "褶片大而圆润，折痕柔和",
        'params': dict(waves_small=0, amp_big=0.32, waves_big=8, big_power=3.0,
                       peak_width=0.55, crease_smooth=0.7),
    },
    'FINE': {
        'label': "密褶",
        'desc': "褶片多而窄，折痕略锐",
        'params': dict(levels=3, waves_big=16, amp_big=0.22, big_power=3.0,
                       peak_width=0.45, crease_smooth=0.3),
    },
    'GENTLE': {
        'label': "微浪",
        'desc': "起伏浅、折痕很圆",
        'params': dict(amp_big=0.14, waves_big=9, big_power=2.6,
                       peak_width=0.5, crease_smooth=0.85),
    },
}
