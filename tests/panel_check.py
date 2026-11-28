"""面板代码检查：用记录调用的假 layout 把两个算子的 draw() 各分支跑一遍。

无头模式不会真的绘制界面，所以这里只验证 Python 层面：
- draw() 的每个分支都能跑通，没有引用不存在的属性；
- prop() 引用的属性名、operator() 的算子名、按钮写入的属性名都真实存在；
- icon= 的图标名存在；
- 条件显示的控件在对应分支下确实显示 / 隐藏；
- 面板上的预设按钮与预设模块逐一对应。
实际的排版效果要在 Blender 窗口里看。

用法：bash tests/run_tests.sh
"""

import sys

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)

import bpy  # noqa: E402

import mesh_generator  # noqa: E402
from mesh_generator import presets, skirt_presets  # noqa: E402
from mesh_generator.shell_generator import MESHGEN_OT_add_shell  # noqa: E402
from mesh_generator.skirt_generator import MESHGEN_OT_add_ruffle_skirt  # noqa: E402


class Recorder:
    """假的 layout：记录所有方法调用和属性赋值，自身可以无限链式调用。"""

    def __init__(self, log, origin=None):
        self.__dict__.update(_log=log, _origin=origin)

    def __getattr__(self, name):
        def call(*args, **kwargs):
            index = len(self._log)
            child = Recorder(self._log, index if name == "operator" else None)
            self._log.append((name, args, kwargs))
            return child
        return call

    def __setattr__(self, name, value):
        self._log.append(("set", (self._origin, name, value), {}))


def operator_rna(idname):
    """算子的 RNA 定义；算子没有注册时会抛异常。"""
    module, name = idname.split(".")
    return getattr(getattr(bpy.ops, module), name).get_rna_type()


def draw_record(rna, draw, overrides):
    """用带全部属性的假算子实例调用 draw()，返回调用记录。"""
    operator = type("FakeOperator", (), {})()
    names = {p.identifier for p in rna.properties}
    for prop in rna.properties:
        if prop.identifier != "rna_type":
            setattr(operator, prop.identifier, prop.default)
    unknown = sorted(set(overrides) - names)
    assert not unknown, f"测试里覆盖了不存在的属性: {unknown}"
    for key, value in overrides.items():
        setattr(operator, key, value)

    log = []
    operator.layout = Recorder(log)
    draw(operator, None)
    return log


def analyze(log):
    """从调用记录里整理出：画出来的属性名、按钮（含写入的参数）、用到的图标。"""
    props, buttons, icons = set(), {}, []
    for index, (name, args, kwargs) in enumerate(log):
        if name == "prop":
            props.add(args[1])
        elif name == "operator":
            buttons[index] = {"idname": args[0], "text": kwargs.get("text"), "params": {}}
        elif name == "set":
            origin, attr, value = args
            buttons[origin]["params"][attr] = value
        if "icon" in kwargs:
            icons.append(kwargs["icon"])
    return props, buttons, icons


def check(rna, draw, overrides, label, valid_icons, shown=(), hidden=(), preset_table=None):
    log = draw_record(rna, draw, overrides)
    names = {p.identifier for p in rna.properties}
    props, buttons, icons = analyze(log)

    unknown = sorted(props - names)
    assert not unknown, f"[{label}] 面板引用了不存在的属性: {unknown}"
    bad_icons = sorted(set(icons) - valid_icons)
    assert not bad_icons, f"[{label}] 不存在的图标: {bad_icons}"

    have = {}
    for button in buttons.values():
        target = operator_rna(button["idname"])
        unknown = sorted(set(button["params"]) - {p.identifier for p in target.properties})
        assert not unknown, f"[{label}] 按钮写入了不存在的属性: {button['idname']} {unknown}"
        assert button["text"] not in have, f"[{label}] 按钮文字重复: {button['text']}"
        have[button["text"]] = (button["idname"], button["params"])
    if preset_table is not None:
        want = {text: (idname, dict(params)) for text, idname, params in preset_table}
        assert have == want, f"[{label}] 面板上的预设按钮与预设模块不一致:\n  面板 {have}\n  预设 {want}"

    missing = sorted(set(shown) - props)
    leaked = sorted(set(hidden) & props)
    assert not missing, f"[{label}] 应显示却没显示的控件: {missing}"
    assert not leaked, f"[{label}] 不该显示却显示了的控件: {leaked}"
    print(f"  [{label}] OK  控件 {len(props)} 项，按钮 {len(buttons)} 个")


SHELL_CASES = [
    # (标签, 覆盖的属性, 应显示的控件, 应隐藏的控件)
    ("默认", {}, ("ellipse_ratio", "rib_amplitude"), ("aperture_pinch",)),
    ("圆形截面", dict(shape='CIRCLE'), (), ("ellipse_ratio", "aperture_pinch")),
    ("螺口截面", dict(shape='APERTURE'), ("ellipse_ratio", "aperture_pinch"), ()),
    ("光滑", dict(profile='SMOOTH'), (), ("rib_amplitude", "rib_count")),
    ("圆形 + 光滑", dict(shape='CIRCLE', profile='SMOOTH'), ("twist_deg", "whorl_overlap"),
     ("ellipse_ratio", "aperture_pinch", "rib_amplitude")),
]

SKIRT_CASES = [
    ("默认", {}, ("small_seam", "phase_small"), ("seed", "tier2_scale", "tier2_phase")),
    ("无小周期", dict(waves_small=0), (), ("small_seam", "phase_small")),
    ("随机起伏", dict(jitter=0.3), ("seed",), ()),
    ("双层", dict(tiers=2), ("tier2_scale", "tier2_phase"), ("seed",)),
    ("无小周期 + 随机 + 双层", dict(waves_small=0, jitter=0.5, tiers=2),
     ("seed", "tier2_scale", "tier2_phase"), ("small_seam", "phase_small")),
]


def main():
    mesh_generator.register()
    valid_icons = {it.identifier for it in
                   bpy.types.UILayout.bl_rna.functions['label'].parameters['icon'].enum_items}

    print("== 海螺面板 ==")
    table = [(meta['label'], "meshgen.add_shell", meta['params']) for meta in presets.PRESETS.values()]
    rna = operator_rna("meshgen.add_shell")
    for label, overrides, shown, hidden in SHELL_CASES:
        check(rna, MESHGEN_OT_add_shell.draw, overrides, label, valid_icons,
              shown, hidden, preset_table=table)

    print("== 裙子面板 ==")
    table = [(meta['label'], "meshgen.add_ruffle_skirt", meta['params'])
             for meta in skirt_presets.PRESETS.values()]
    rna = operator_rna("meshgen.add_ruffle_skirt")
    for label, overrides, shown, hidden in SKIRT_CASES:
        check(rna, MESHGEN_OT_add_ruffle_skirt.draw, overrides, label, valid_icons,
              shown, hidden, preset_table=table)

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
