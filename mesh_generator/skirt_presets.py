"""褶边裙子预设：一键套用参数组合。

只列出与默认值不同的参数；默认值见 RuffleParams。
"""

PRESETS = {
    'SINGLE': {
        'label': "单层褶边",
        'desc': "一层褶边，大波上叠细齿",
        'params': dict(tiers=1),
    },
    'DOUBLE': {
        'label': "双层褶边",
        'desc': "两层褶边，第二层更长、错开相位",
        'params': dict(tiers=2, tier2_scale=1.4, tier2_phase=90.0, amp_big=0.20),
    },
    'SOFT': {
        'label': "大波浪",
        'desc': "只有大周期的柔软波浪",
        'params': dict(tiers=1, waves_small=0, amp_big=0.28, waves_big=8,
                       big_power=1.1),
    },
    'FINE': {
        'label': "密褶",
        'desc': "三级细分，细齿为主的密褶",
        'params': dict(tiers=1, levels=3, rows_per_level=3, waves_big=16,
                       amp_big=0.14, amp_small=0.08, small_seam=0.85),
    },
}
