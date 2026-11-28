"""边界褶边的预设：一键套用参数组合。

只列出与默认值不同的参数；默认值见 FrillParams。
"""

PRESETS = {
    'SOFT': {
        'label': "大波浪",
        'desc': "只有大周期的柔软波浪，外凸明显",
        'params': dict(waves_small=0, amp_big=0.28, waves_big=8, big_power=1.1,
                       peak_width=0.72),
    },
    'FINE': {
        'label': "密褶",
        'desc': "三级细分，细褶为主",
        'params': dict(levels=3, waves_big=16, amp_big=0.14, amp_small=0.08,
                       peak_width=0.75),
    },
    'GENTLE': {
        'label': "微浪",
        'desc': "小幅度、低频，几乎平直的荷叶边",
        'params': dict(amp_big=0.08, amp_small=0.02, waves_big=6, waves_small=24,
                       peak_width=0.58),
    },
}
