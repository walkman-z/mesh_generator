"""面板代码检查：用记录调用的假 layout 把面板 draw() 的各分支跑一遍。

无头模式不会真的绘制界面，所以这里只验证 Python 层面：
- draw() 的每个分支都能跑通，没有引用不存在的属性；
- prop() 引用的属性名、operator() 的算子名、按钮写入的属性名（含枚举取值）都真实存在；
- icon= 的图标名存在；
- 条件显示的控件在对应分支下确实显示 / 隐藏；
- F9 面板与 N 面板上的预设按钮，与预设模块逐一对应；
- N 面板在 没选中物体 / 普通网格 / 海螺 / 裙子 / 非物体模式 / 出错 各情形下画出的内容正确；
- N 面板注册在 3D 视图侧栏、标签为“网格生成器”。
实际的排版效果要在 Blender 窗口里看。

用法：bash tests/run_tests.sh
"""

import sys
from collections import namedtuple
from types import SimpleNamespace

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)

import bpy  # noqa: E402

import mesh_generator  # noqa: E402
from mesh_generator import (live, panels, presets, shell_generator,  # noqa: E402
                            skirt_generator, skirt_presets,
                            bow_generator, bow_presets, star_generator, star_presets,
                            gem_generator, gem_presets,
                            fan_generator, fan_presets, umbrella_generator, umbrella_presets)
from mesh_generator.shell_generator import MESHGEN_OT_add_shell  # noqa: E402
from mesh_generator.skirt_generator import MESHGEN_OT_add_ruffle_skirt  # noqa: E402
from mesh_generator.bow_generator import MESHGEN_OT_add_bow  # noqa: E402
from mesh_generator.star_generator import MESHGEN_OT_add_star  # noqa: E402
from mesh_generator.gem_generator import MESHGEN_OT_add_gem  # noqa: E402
from mesh_generator.fan_generator import MESHGEN_OT_add_fan  # noqa: E402
from mesh_generator.umbrella_generator import MESHGEN_OT_add_umbrella  # noqa: E402

NEW_BUTTONS = [("meshgen.add_shell", "海螺/贝壳"), ("meshgen.add_ruffle_skirt", "褶边裙子"),
               ("meshgen.add_bow", "蝴蝶结"), ("meshgen.add_star", "多角星"),
               ("meshgen.add_gem", "宝石"), ("meshgen.add_fan", "折扇"),
               ("meshgen.add_umbrella", "雨伞")]
PRESET_TABLES = {shell_generator: presets.PRESETS, skirt_generator: skirt_presets.PRESETS,
                 bow_generator: bow_presets.PRESETS, star_generator: star_presets.PRESETS,
                 gem_generator: gem_presets.PRESETS, fan_generator: fan_presets.PRESETS,
                 umbrella_generator: umbrella_presets.PRESETS}
LOCKED_NOTE = "回到物体模式后才能调参数"

Button = namedtuple("Button", "idname text params")


class Trace:
    """一次 draw() 留下的调用记录。"""

    def __init__(self):
        self.calls = []     # (序号, 方法名, 位置参数, 关键字参数)
        self.attrs = {}     # 第 index 次调用返回的对象上被赋值的属性

    def operators(self, idname=None):
        return [Button(args[0], kwargs.get("text"), dict(self.attrs.get(index, {})))
                for index, name, args, kwargs in self.calls
                if name == "operator" and (idname is None or args[0] == idname)]

    def props(self):
        return [args[1] for _index, name, args, _kwargs in self.calls if name == "prop"]

    def labels(self):
        return [kwargs.get("text") for _index, name, _args, kwargs in self.calls if name == "label"]

    def icons(self):
        return [kwargs["icon"] for _index, _name, _args, kwargs in self.calls if "icon" in kwargs]

    def children(self, name):
        """所有名为 name 的调用所返回的对象，以及它们上面被赋值的属性。"""
        return [dict(self.attrs.get(index, {})) for index, n, _args, _kwargs in self.calls if n == name]


class Recorder:
    """假的 layout：记录所有方法调用和属性赋值，自身可以无限链式调用。"""

    def __init__(self, trace, index):
        self.__dict__.update(_trace=trace, _index=index)

    def __getattr__(self, name):
        def call(*args, **kwargs):
            index = len(self._trace.calls)
            self._trace.calls.append((index, name, args, kwargs))
            return Recorder(self._trace, index)
        return call

    def __setattr__(self, name, value):
        self._trace.attrs.setdefault(self._index, {})[name] = value


def operator_rna(idname):
    """算子的 RNA 定义；算子没有注册时会抛异常。"""
    module, name = idname.split(".")
    return getattr(getattr(bpy.ops, module), name).get_rna_type()


def draw_operator(rna, draw, overrides):
    """用带全部属性的假算子实例调用算子的 draw()（F9 面板）。"""
    operator = type("FakeOperator", (), {})()
    names = {p.identifier for p in rna.properties}
    for prop in rna.properties:
        if prop.identifier != "rna_type":
            setattr(operator, prop.identifier, prop.default)
    unknown = sorted(set(overrides) - names)
    assert not unknown, f"测试里覆盖了不存在的属性: {unknown}"
    for key, value in overrides.items():
        setattr(operator, key, value)
    trace = Trace()
    operator.layout = Recorder(trace, -1)
    draw(operator, None)
    return trace


def draw_sidebar(obj, mode='OBJECT'):
    """用给定的“当前物体 / 模式”调用 N 面板的 draw()。"""
    trace = Trace()
    panel = SimpleNamespace(layout=Recorder(trace, -1))
    panels.VIEW3D_PT_mesh_generator.draw(panel, SimpleNamespace(active_object=obj, mode=mode))
    return trace


def as_in_mode(obj, mode):
    """同一个物体，但看起来处于别的模式（后台模式进不了雕刻模式，只能这样模拟）。"""
    return SimpleNamespace(mode=mode, name=obj.name, type=obj.type,
                           meshgen_shell=obj.meshgen_shell, meshgen_skirt=obj.meshgen_skirt,
                           meshgen_frill=obj.meshgen_frill,
                           meshgen_bow=obj.meshgen_bow, meshgen_star=obj.meshgen_star,
                           meshgen_gem=obj.meshgen_gem,
                           meshgen_fan=obj.meshgen_fan, meshgen_umbrella=obj.meshgen_umbrella)


def validate(trace, label, valid_icons):
    bad_icons = sorted(set(trace.icons()) - valid_icons)
    assert not bad_icons, f"[{label}] 不存在的图标: {bad_icons}"
    for button in trace.operators():
        properties = {p.identifier: p for p in operator_rna(button.idname).properties}
        for name, value in button.params.items():
            assert name in properties, f"[{label}] 按钮写入了不存在的属性: {button.idname}.{name}"
            if properties[name].type == 'ENUM':
                items = {item.identifier for item in properties[name].enum_items}
                assert value in items, f"[{label}] {button.idname}.{name} 不是合法取值: {value!r}"


def check_operator(rna, draw, overrides, label, valid_icons, shown=(), hidden=(),
                   preset_table=None, greyed_rows=0, notes=()):
    """greyed_rows：应被灰掉的行数；notes：应出现的提示文字。"""
    trace = draw_operator(rna, draw, overrides)
    validate(trace, label, valid_icons)

    names = {p.identifier for p in rna.properties}
    props = set(trace.props())
    unknown = sorted(props - names)
    assert not unknown, f"[{label}] 面板引用了不存在的属性: {unknown}"

    have = {button.text: (button.idname, button.params) for button in trace.operators()}
    assert len(have) == len(trace.operators()), f"[{label}] 按钮文字重复"
    if preset_table is not None:
        want = {text: (idname, dict(params)) for text, idname, params in preset_table}
        assert have == want, f"[{label}] 面板上的预设按钮与预设模块不一致:\n  面板 {have}\n  预设 {want}"

    missing = sorted(set(shown) - props)
    leaked = sorted(set(hidden) & props)
    assert not missing, f"[{label}] 应显示却没显示的控件: {missing}"
    assert not leaked, f"[{label}] 不该显示却显示了的控件: {leaked}"
    disabled = sum(1 for attrs in trace.children("row") if attrs.get("enabled") is False)
    assert disabled == greyed_rows, f"[{label}] 灰掉的行数 {disabled} != 期望 {greyed_rows}"
    for note in notes:
        assert note in trace.labels(), f"[{label}] 缺少提示“{note}”，实际画了: {trace.labels()}"
    print(f"  F9 面板 [{label}] OK  控件 {len(props)} 项，按钮 {len(trace.operators())} 个")


def check_sidebar(label, obj, owner=None, note=None, locked=False, error=None, valid_icons=frozenset()):
    trace = draw_sidebar(obj)
    validate(trace, label, valid_icons)

    new_ids = {idname for idname, _text in NEW_BUTTONS}
    new = [(b.idname, b.text) for b in trace.operators() if b.idname in new_ids]
    assert new == NEW_BUTTONS, f"[{label}] 新建按钮不对: {new}"

    preset_buttons = trace.operators("meshgen.apply_preset")
    detach = trace.operators("meshgen.detach")
    columns = trace.children("column")
    labels = trace.labels()

    if owner is None:
        assert not trace.props(), f"[{label}] 不该显示参数控件: {trace.props()}"
        assert not preset_buttons and not detach and not columns, f"[{label}] 不该显示预设、解除按钮或参数区"
        if note is not None:
            assert note in labels, f"[{label}] 缺少提示“{note}”，实际画了: {labels}"
        print(f"  N 面板 [{label}] OK  只有新建按钮" + (f"和一句提示" if note else ""))
        return

    settings = getattr(obj, owner.SETTINGS)
    legal = set(live.names(settings))
    props = set(trace.props())
    assert props <= legal, f"[{label}] 面板引用了不属于参数组的属性: {sorted(props - legal)}"
    expected = Trace()
    owner.draw_params(Recorder(expected, -1), settings)
    assert props == set(expected.props()), f"[{label}] N 面板的参数与生成器的 draw_params 不一致"

    want = {meta['label']: {"kind": owner.KIND, "preset": key} for key, meta in PRESET_TABLES[owner].items()}
    have = {button.text: button.params for button in preset_buttons}
    assert have == want, f"[{label}] N 面板的预设按钮不对:\n  面板 {have}\n  预设 {want}"

    assert len(detach) == 1, f"[{label}] 应恰有一个“解除参数关联”按钮"
    assert len(columns) == 1, f"[{label}] 应恰有一个参数区"
    if locked:
        assert columns[0].get("enabled") is False, f"[{label}] 非物体模式下参数区应不可编辑"
        assert labels.count(LOCKED_NOTE) == 1, f"[{label}] 应提示先回到物体模式"
    else:
        assert columns[0].get("enabled", None) is True, f"[{label}] 物体模式下参数区应可编辑"
        assert LOCKED_NOTE not in labels, f"[{label}] 物体模式下不该出现“回到物体模式”的提示"
    if error is None:
        assert not any(text and "测试错误" in text for text in labels), f"[{label}] 没有出错却显示了错误"
    else:
        assert error in labels, f"[{label}] 应显示出错原因，实际画了: {labels}"
    print(f"  N 面板 [{label}] OK  控件 {len(props)} 项，预设 {len(preset_buttons)} 个"
          + ("，已锁定" if locked else "") + ("，显示出错原因" if error else ""))


SHELL_CASES = [
    # (标签, 覆盖的属性, 应显示的控件, 应隐藏的控件)
    ("默认", {}, ("ellipse_ratio", "rib_amplitude"), ("aperture_pinch",)),
    ("圆形截面", dict(shape='CIRCLE'), (), ("ellipse_ratio", "aperture_pinch")),
    ("螺口截面", dict(shape='APERTURE'), ("ellipse_ratio", "aperture_pinch"), ()),
    ("光滑", dict(profile='SMOOTH'), (), ("rib_amplitude", "rib_count")),
    ("圆形 + 光滑", dict(shape='CIRCLE', profile='SMOOTH'), ("twist_deg", "whorl_overlap"),
     ("ellipse_ratio", "aperture_pinch", "rib_amplitude")),
]

# 细分级数不足 2 时，小波不会出现，面板要说明原因
SMALL_WAVE_NOTE = "小波只出现在第二次细分之后，请把细分级数调到 2 以上"

SKIRT_CASES = [
    # (标签, 覆盖的属性, 应显示的控件, 应隐藏的控件, 其他期望)
    # 缝线处默认继承裙身的张角：手动角度仍然显示，但灰掉
    ("默认", {}, ("seam_follow_body", "flare_seam", "phase_small"),
     ("seed", "tier2_scale", "tier2_phase"), dict(greyed_rows=1)),
    ("手动缝线角度", dict(seam_follow_body=False), ("seam_follow_body", "flare_seam"), (),
     dict(greyed_rows=0)),
    ("无小周期", dict(waves_small=0), ("seam_follow_body",), ("phase_small",)),
    ("只有一级细分", dict(levels=1), ("phase_small",), (), dict(notes=(SMALL_WAVE_NOTE,))),
    ("随机起伏", dict(jitter=0.3), ("seed",), ()),
    ("双层", dict(tiers=2), ("tier2_scale", "tier2_phase"), ("seed",)),
    ("无小周期 + 随机 + 双层", dict(waves_small=0, jitter=0.5, tiers=2),
     ("seed", "tier2_scale", "tier2_phase"), ("phase_small",)),
]


def main():
    mesh_generator.register()
    valid_icons = {it.identifier for it in
                   bpy.types.UILayout.bl_rna.functions['label'].parameters['icon'].enum_items}

    print("== F9 面板 ==")
    table = [(meta['label'], "meshgen.add_shell", meta['params']) for meta in presets.PRESETS.values()]
    rna = operator_rna("meshgen.add_shell")
    for label, overrides, shown, hidden in SHELL_CASES:
        check_operator(rna, MESHGEN_OT_add_shell.draw, overrides, label, valid_icons,
                       shown, hidden, preset_table=table)
    table = [(meta['label'], "meshgen.add_ruffle_skirt", meta['params'])
             for meta in skirt_presets.PRESETS.values()]
    rna = operator_rna("meshgen.add_ruffle_skirt")
    for case in SKIRT_CASES:
        label, overrides, shown, hidden = case[:4]
        extra = dict(case[4]) if len(case) > 4 else {}
        # 缝线处默认继承裙身的张角，此时手动角度那一行灰掉；取消继承后恢复可编辑
        extra.setdefault("greyed_rows", 1 if overrides.get("seam_follow_body", True) else 0)
        check_operator(rna, MESHGEN_OT_add_ruffle_skirt.draw, overrides, label, valid_icons,
                       shown, hidden, preset_table=table, **extra)

    # 蝴蝶结、多角星：控件少、无分支，只验控件与预设按钮对得上
    for mod, op_cls, preset_mod, label in (
            (bow_generator, MESHGEN_OT_add_bow, bow_presets, "蝴蝶结"),
            (star_generator, MESHGEN_OT_add_star, star_presets, "多角星"),
            (gem_generator, MESHGEN_OT_add_gem, gem_presets, "宝石"),
            (fan_generator, MESHGEN_OT_add_fan, fan_presets, "折扇"),
            (umbrella_generator, MESHGEN_OT_add_umbrella, umbrella_presets, "雨伞")):
        table = [(meta['label'], op_cls.bl_idname, meta['params'])
                 for meta in preset_mod.PRESETS.values()]
        rna = operator_rna(op_cls.bl_idname)
        check_operator(rna, op_cls.draw, {}, label, valid_icons, (), (),
                       preset_table=table)

    print("== N 面板 ==")
    panel = bpy.types.VIEW3D_PT_mesh_generator
    assert panel.is_registered, "N 面板没有注册"
    assert (panel.bl_space_type, panel.bl_region_type, panel.bl_category) == ('VIEW_3D', 'UI', "网格生成器"), \
        "N 面板没有注册在 3D 视图侧栏的“网格生成器”标签下"

    assert bpy.ops.meshgen.add_shell(segments_per_turn=12, ring_segments=8) == {'FINISHED'}
    shell = bpy.context.view_layer.objects.active
    assert bpy.ops.meshgen.add_ruffle_skirt(base_segments=12, body_rows=2) == {'FINISHED'}
    skirt = bpy.context.view_layer.objects.active
    assert bpy.ops.meshgen.add_bow(segments=12, rings=2) == {'FINISHED'}
    bow = bpy.context.view_layer.objects.active
    assert bpy.ops.meshgen.add_star(points=6) == {'FINISHED'}
    star = bpy.context.view_layer.objects.active
    assert bpy.ops.meshgen.add_gem(sides=8) == {'FINISHED'}
    gem = bpy.context.view_layer.objects.active
    assert bpy.ops.meshgen.add_fan(ribs=8) == {'FINISHED'}
    fan = bpy.context.view_layer.objects.active
    assert bpy.ops.meshgen.add_umbrella(ribs=8) == {'FINISHED'}
    umbrella = bpy.context.view_layer.objects.active
    cube = bpy.data.objects["Cube"]

    check_sidebar("没有选中物体", None, valid_icons=valid_icons)
    check_sidebar("普通网格", cube, note="选中的物体不是本插件生成的", valid_icons=valid_icons)
    check_sidebar("海螺", shell, owner=shell_generator, valid_icons=valid_icons)
    check_sidebar("裙子", skirt, owner=skirt_generator, valid_icons=valid_icons)
    check_sidebar("蝴蝶结", bow, owner=bow_generator, valid_icons=valid_icons)
    check_sidebar("多角星", star, owner=star_generator, valid_icons=valid_icons)
    check_sidebar("宝石", gem, owner=gem_generator, valid_icons=valid_icons)
    check_sidebar("折扇", fan, owner=fan_generator, valid_icons=valid_icons)
    check_sidebar("雨伞", umbrella, owner=umbrella_generator, valid_icons=valid_icons)
    check_sidebar("海螺 · 编辑模式", as_in_mode(shell, 'EDIT'), owner=shell_generator, locked=True,
                  valid_icons=valid_icons)
    check_sidebar("裙子 · 雕刻模式", as_in_mode(skirt, 'SCULPT'), owner=skirt_generator, locked=True,
                  valid_icons=valid_icons)
    check_sidebar("蝴蝶结 · 编辑模式", as_in_mode(bow, 'EDIT'), owner=bow_generator, locked=True,
                  valid_icons=valid_icons)
    check_sidebar("多角星 · 雕刻模式", as_in_mode(star, 'SCULPT'), owner=star_generator, locked=True,
                  valid_icons=valid_icons)
    check_sidebar("宝石 · 编辑模式", as_in_mode(gem, 'EDIT'), owner=gem_generator, locked=True,
                  valid_icons=valid_icons)
    check_sidebar("折扇 · 雕刻模式", as_in_mode(fan, 'SCULPT'), owner=fan_generator, locked=True,
                  valid_icons=valid_icons)
    check_sidebar("雨伞 · 编辑模式", as_in_mode(umbrella, 'EDIT'), owner=umbrella_generator,
                  locked=True, valid_icons=valid_icons)

    print("== N 面板 · 波浪化段 ==")
    # 物体模式：只有提示
    trace = draw_sidebar(shell, mode='OBJECT')
    hint = [t for t in trace.labels() if "编辑模式下选中一排边" in t]
    assert hint, f"物体模式应提示去编辑模式: {trace.labels()}"
    assert not trace.operators("meshgen.wave_edges"), "物体模式不该有波浪按钮"
    print("  N 面板 [波浪 · 物体模式] OK  只有提示")

    # 编辑模式、无关联：显示生成按钮
    trace = draw_sidebar(shell, mode='EDIT_MESH')
    assert trace.operators("meshgen.wave_edges"), "编辑模式应有波浪化按钮"
    print("  N 面板 [波浪 · 编辑模式 · 无关联] OK  有生成按钮")

    # 有关联：显示参数 + 固定/恢复
    import json as _json2
    cube.meshgen_wave.is_generated = True
    cube.meshgen_wave.wave_data = _json2.dumps(
        {"coords": [[0, 0, 0]] * 12, "order": list(range(12)), "closed": False,
         "total": 24, "dirs": [[0, 1, 0]] * 12})
    try:
        trace = draw_sidebar(cube, mode='EDIT_MESH')
        validate(trace, "普通网格 · 编辑模式 · 波浪", valid_icons)
        assert trace.operators("meshgen.wave_fix"), "应有关联中的固定按钮"
        assert trace.operators("meshgen.wave_clear"), "应有恢复原始按钮"
        assert trace.operators("meshgen.wave_reseed"), "应有换一批起伏的按钮"
        legal = {p.identifier for p in cube.meshgen_wave.bl_rna.properties} - {"rna_type", "name"}
        props = set(trace.props())
        assert props <= legal, f"波浪参数引用了不存在的属性: {sorted(props - legal)}"
        # 单边模式才显示反转
        assert "flip" not in props, "对称模式下不该显示反转"
        cube.meshgen_wave.one_side = True
        trace2 = draw_sidebar(cube, mode='EDIT_MESH')
        assert "flip" in set(trace2.props()), "单边模式下应显示反转"
        assert "shape" in props, "应显示波形切换"
        assert "even_arc" in props, "应显示点按弧长均分的开关"
        print(f"  N 面板 [波浪 · 有关联] OK  参数 {len(props)} 项（含波形切换），单边时显示反转")
    finally:
        cube.meshgen_wave.is_generated = False
        cube.meshgen_wave.wave_data = ""
        cube.meshgen_wave.one_side = False

    print("== N 面板 · 边界褶边段 ==")
    import json
    from mesh_generator import frill_generator, frill_presets, wave_generator
    LOOP_DATA_8 = json.dumps({"indices": list(range(1, 9)), "points": [[0, 0, 0]] * 8})
    FRILL_HINT = "编辑模式下选中一段连续的边（Alt+点击可选一整圈），再点生成"
    EDIT_HINT = "这个物体上还没有关联中的褶边"
    from mesh_generator import frill_generator, frill_presets

    # 物体模式：只有一句“去编辑模式”的提示，没有生成按钮
    trace = draw_sidebar(shell, mode='OBJECT')
    assert FRILL_HINT in trace.labels(), f"物体模式应提示去编辑模式: {trace.labels()}"
    assert not trace.operators("meshgen.add_frill"), "物体模式不该有生成按钮"
    print("  N 面板 [物体模式] OK  只有提示")

    # 编辑模式、无关联：有生成按钮和“还没有褶边”的提示
    trace = draw_sidebar(shell, mode='EDIT_MESH')
    assert trace.operators("meshgen.add_frill"), "编辑模式应有生成按钮"
    assert EDIT_HINT in trace.labels(), f"无关联时应提示: {trace.labels()}"
    print("  N 面板 [编辑模式 · 无关联] OK  有生成按钮和提示")

    # 编辑模式、有关联：预设按钮 + 参数区 + 解除按钮。
    # 用一个没有其他生成器关联的物体（Cube），整条 trace 就只含褶边段
    cube.meshgen_frill.is_generated = True
    cube.meshgen_frill.loop_data = LOOP_DATA_8
    try:
        trace = draw_sidebar(cube, mode='EDIT_MESH')
        validate(trace, "普通网格 · 编辑模式 · 褶边", valid_icons)
        want = {meta['label']: {"kind": frill_generator.KIND, "preset": key}
                for key, meta in frill_presets.PRESETS.items()}
        have = {b.text: b.params for b in trace.operators("meshgen.apply_preset")
                if b.params.get("kind") == frill_generator.KIND}
        assert have == want, f"褶边预设按钮不对:\n  面板 {have}\n  预设 {want}"
        assert trace.operators("meshgen.detach_frill"), "应有关联中的解除按钮"
        assert trace.operators("meshgen.delete_frill"), "应有删除褶边按钮"
        legal = {p.identifier for p in cube.meshgen_frill.bl_rna.properties} - {"rna_type", "name"}
        props = set(trace.props())
        assert props <= legal, f"褶边参数引用了不存在的属性: {sorted(props - legal)}"
        note = "上限：大周期 8，小周期 16（每级 2 倍细分）"
        assert note in trace.labels(), f"应显示周期上限: {trace.labels()}"
        # 8 点环是偶数：选了全四边就不该出现“只能按三角+四边生成”的提示
        odd_hint = [t for t in trace.labels() if "全四边需要偶数" in t]
        assert not odd_hint, f"偶数环不该提示退回三角: {odd_hint}"
        print(f"  N 面板 [编辑模式 · 有关联] OK  参数 {len(props)} 项，预设 {len(want)} 个")
    finally:
        cube.meshgen_frill.is_generated = False
        cube.meshgen_frill.loop_data = ""
        cube.meshgen_frill.subdiv = 2
        cube.meshgen_frill.transition = 'QUAD'

    # 奇数边界点数 + 全四边：必须提示只能按三角 + 四边生成
    cube.meshgen_frill.is_generated = True
    cube.meshgen_frill.transition = 'QUAD'
    cube.meshgen_frill.loop_data = json.dumps({"indices": list(range(1, 8)),
                                               "points": [[0, 0, 0]] * 7})
    try:
        trace = draw_sidebar(cube, mode='EDIT_MESH')
        validate(trace, "普通网格 · 编辑模式 · 奇数边界", valid_icons)
        hint = [t for t in trace.labels() if "全四边需要偶数" in t]
        assert hint, f"奇数边界 + 全四边应给出提示: {trace.labels()}"
        print(f"  N 面板 [奇数边界 + 全四边] OK  提示：{hint[0]}")
    finally:
        cube.meshgen_frill.is_generated = False
        cube.meshgen_frill.loop_data = ""
        cube.meshgen_frill.transition = 'QUAD'

    # 全四边 + 细分倍数 > 2：提示全四边只能用 2 倍
    cube.meshgen_frill.is_generated = True
    cube.meshgen_frill.transition = 'QUAD'
    cube.meshgen_frill.subdiv = 4
    cube.meshgen_frill.loop_data = json.dumps({"indices": list(range(1, 9)),
                                               "points": [[0, 0, 0]] * 8})
    try:
        trace = draw_sidebar(cube, mode='EDIT_MESH')
        validate(trace, "普通网格 · 编辑模式 · 倍数冲突", valid_icons)
        hint = [t for t in trace.labels() if "全四边只能用 2 倍" in t]
        assert hint, f"全四边 + 4 倍应提示只能用 2 倍: {trace.labels()}"
        print(f"  N 面板 [全四边 + 4 倍] OK  提示：{hint[0]}")
    finally:
        cube.meshgen_frill.is_generated = False
        cube.meshgen_frill.loop_data = ""
        cube.meshgen_frill.subdiv = 2

    # 开链：不显示全四边选项带来的误导，提示两端自由
    cube.meshgen_frill.is_generated = True
    cube.meshgen_frill.loop_data = json.dumps({"indices": list(range(1, 9)),
                                               "points": [[0, 0, 0]] * 8,
                                               "closed": False})
    try:
        trace = draw_sidebar(cube, mode='EDIT_MESH')
        validate(trace, "普通网格 · 编辑模式 · 开链", valid_icons)
        hint = [t for t in trace.labels() if "两端自由" in t]
        assert hint, f"开链应提示两端自由: {trace.labels()}"
        print(f"  N 面板 [开链] OK  提示：{hint[0]}")
    finally:
        cube.meshgen_frill.is_generated = False
        cube.meshgen_frill.loop_data = ""

    # 关联中但失效：显示出错原因
    cube.meshgen_frill.is_generated = True
    cube.meshgen_frill.loop_data = LOOP_DATA_8
    cube.meshgen_frill.rebuild_error = "测试错误：原网格顶点位置已变化"
    try:
        trace = draw_sidebar(cube, mode='EDIT_MESH')
        assert cube.meshgen_frill.rebuild_error in trace.labels(), "应显示失效原因"
        print("  N 面板 [关联已失效] OK  显示失效原因")
    finally:
        cube.meshgen_frill.is_generated = False
        cube.meshgen_frill.loop_data = ""
        cube.meshgen_frill.rebuild_error = ""

    settings = shell.meshgen_shell
    settings.rebuild_error = "测试错误：网格带形态键"
    try:
        check_sidebar("海螺 · 上次重建失败", shell, owner=shell_generator, error=settings.rebuild_error,
                      valid_icons=valid_icons)
    finally:
        settings.rebuild_error = ""
    check_sidebar("海螺 · 错误清除后", shell, owner=shell_generator, valid_icons=valid_icons)

    print("PANEL_CHECK_OK")


try:
    main()
except AssertionError as e:
    print(f"PANEL_CHECK_FAIL: {e}")
    sys.exit(1)
except Exception as e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    print(f"PANEL_CHECK_FAIL: {e}")
    sys.exit(1)
