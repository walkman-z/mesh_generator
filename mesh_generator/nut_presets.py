"""螺母的预设。只列出与默认值不同的参数；默认值见 NutParams。"""

PRESETS = {
    'HEX_NUT': {
        'label': "六角螺母",
        'desc': "最标准的内六角螺母",
        'params': dict(across_flats=0.28, thickness=0.12, bore_radius=0.10),
    },
    'THIN': {
        'label': "薄螺母",
        'desc': "薄型锁紧螺母，高度只有一半",
        'params': dict(across_flats=0.26, thickness=0.06, bore_radius=0.10),
    },
    'HEAVY': {
        'label': "重型螺母",
        'desc': "又大又厚，用于重型结构",
        'params': dict(across_flats=0.40, thickness=0.20, bore_radius=0.14,
                       chamfer=0.20),
    },
    'CAP': {
        'label': "盖形螺母",
        'desc': "厚一些、小倒角，接近盖形螺母的轮廓",
        'params': dict(across_flats=0.26, thickness=0.18, bore_radius=0.09,
                       chamfer=0.30, bore_chamfer=0.10),
    },
    'FLANGE': {
        'label': "法兰面感",
        'desc': "大对边、薄身，像带法兰的螺母",
        'params': dict(across_flats=0.36, thickness=0.09, bore_radius=0.11,
                       chamfer=0.26, bore_chamfer=0.30),
    },
}
