"""边界褶边的预设：一键套用参数组合。

只列出与默认值不同的参数；默认值见 FrillParams。
"""

PRESETS = {
    'SOFT': {
        'label': "大波浪",
        'desc': "褶片大而圆润，折缝柔和",
        'params': dict(waves_big=8, amp_big=0.8, peak_width=0.75, crease_smooth=0.5,
                       big_power=1.2),
    },
    'FINE': {
        'label': "密褶",
        'desc': "褶片多而窄、折缝清楚",
        'params': dict(levels=3, waves_big=16, amp_big=0.9, peak_width=0.7,
                       crease_smooth=0.2, big_power=1.0),
    },
    'GENTLE': {
        'label': "微浪",
        'desc': "起伏浅，接近一圈荷叶边",
        'params': dict(waves_big=9, amp_big=0.35, peak_width=0.65, crease_smooth=0.7,
                       big_power=1.5),
    },
}
