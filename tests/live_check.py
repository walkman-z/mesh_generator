"""实时调参的隔离环境测试：参数存在物体上，一改动就原地重建网格。

覆盖两个生成器：
- 新建时把参数存到物体上，并标记为“本插件生成的”；
- 每个参数改动后恰好重建一次，网格与“按当前参数重新生成”的结果一致；
- 把预设套到已有物体上：形状参数换成预设的，尺寸 / 细分保持不变，结果确定；
- 复制出来的物体各自独立；链接复制（共用网格）的物体不带动原件；
- 编辑模式下不碰网格；带形态键时拒绝重建并写明原因；细分过高时拒绝；
- 撤销 / 重做时参数和网格一起退回；存盘再打开后参数还在；
- 解除参数关联；对无关物体套预设被拒绝，且不在它上面留下任何东西。

用法：bash tests/run_tests.sh
"""

import math
import os
import sys
import tempfile
from collections import namedtuple

WS = r"D:\DEEPSEEK\网格生成器"
sys.path.insert(0, WS)

import bpy  # noqa: E402

import mesh_generator  # noqa: E402
from mesh_generator import (live, panels, presets, ruffle_math, shell_generator,  # noqa: E402
                            shell_math, skirt_generator, skirt_presets)
from mesh_generator.ruffle_math import RuffleParams  # noqa: E402
from mesh_generator.shell_math import ShellParams  # noqa: E402

ATTRS = (shell_generator.SETTINGS, skirt_generator.SETTINGS)

# module：生成器模块；params：纯数据参数类；build / count：数学层的生成与顶点数估算；
# op：新建算子；presets：预设表；low_res：测试用的低细分；
# manual：套预设之前手动改过的值（既改尺寸细分，也改形状参数）；
# varied：逐个改动时用的新值；resolution：用来测试“细分过高”的（参数名, 调大一档的值）；
# probe：撤销 / 存盘测试用的（参数名, 新值）
Generator = namedtuple("Generator", "label module params build count op presets low_res manual varied resolution probe")

SHELL = Generator(
    "海螺", shell_generator, ShellParams, shell_math.build_mesh_data, shell_generator.count_vertices,
    lambda: bpy.ops.meshgen.add_shell, presets.PRESETS,
    low_res=dict(segments_per_turn=12, ring_segments=8),
    manual=dict(a=2.0, scale=1.5, segments_per_turn=20, ring_segments=12, smooth_shade=False,
                cap_aperture=True,                                   # 尺寸 / 细分 / 显示：套预设时应保持
                whorl_ratio=0.3, shape='APERTURE', pitch=0.5),      # 形状：套预设时应回到默认
    varied=dict(a=2.0, growth=1.45, n_turns=5.0, whorl_overlap=0.3, pitch=0.9, whorl_ratio=0.2,
                shape='APERTURE', ellipse_ratio=1.8, aperture_pinch=0.4, tilt_deg=20.0,
                twist_deg=15.0, profile='SMOOTH', rib_amplitude=0.1, rib_count=7,
                cap_aperture=True, smooth_shade=False, segments_per_turn=20, ring_segments=12,
                scale=1.5),
    resolution=("ring_segments", 16), probe=("growth", 1.77),
)

SKIRT = Generator(
    "裙子", skirt_generator, RuffleParams, skirt_generator._build, ruffle_math.count_vertices,
    lambda: bpy.ops.meshgen.add_ruffle_skirt, skirt_presets.PRESETS,
    low_res=dict(base_segments=12, body_rows=2, rows_per_level=1),
    manual=dict(waist_radius=0.5, hem_radius=1.2, skirt_length=0.9, waistband_height=0.25,
                flare_power=1.3, body_rows=3, base_segments=16, transition='QUAD',
                scale=1.5, smooth_shade=False, seam_follow_body=False,   # 裙身 / 细分 / 显示：套预设时应保持
                ruffle_width=0.2, waves_big=5, tiers=2, levels=1),   # 褶边形状：套预设时应回到默认
    varied=dict(waist_radius=0.5, hem_radius=1.2, skirt_length=0.9, waistband_height=0.25,
                flare_power=1.3, body_rows=3, base_segments=16, levels=3, rows_per_level=2,
                ruffle_width=0.6, flare_seam=60.0, flare_edge=50.0, row_bias=1.5,
                transition='QUAD', waves_big=8, amp_big=0.2, phase_big=10.0, big_power=1.1,
                waves_small=0, amp_small=0.08, phase_small=5.0, jitter=0.3, seam_follow_body=False,
                seed=7, tiers=2, tier2_scale=1.8, tier2_phase=45.0, smooth_shade=False, scale=1.5),
    resolution=("rows_per_level", 4), probe=("ruffle_width", 0.77),
)

# 细分高到远超顶点上限的参数，用来确认“新建”会直接拒绝
CRAZY = {
    id(shell_generator): dict(ring_segments=128, segments_per_turn=2000, n_turns=100.0),
    id(skirt_generator): dict(base_segments=1024, body_rows=1, levels=5, rows_per_level=32, tiers=2),
}


class Counter:
    """统计 live.rebuild 被调用的次数（n）和真正完成重建的次数（done）。

    批量写入参数时回调照常触发，但 rebuild 发现处于批量写入状态会直接返回，
    不算一次重建。
    """

    def __enter__(self):
        self.n = 0
        self.done = 0
        self._orig = live.rebuild

        def counted(*args, **kwargs):
            self.n += 1
            result = self._orig(*args, **kwargs)
            self.done += 1 if result else 0
            return result
        live.rebuild = counted
        return self

    def __exit__(self, *exc):
        live.rebuild = self._orig


def close(actual, expected):
    if isinstance(expected, float):
        return math.isclose(actual, expected, rel_tol=1e-6, abs_tol=1e-6)
    return actual == expected


def active():
    return bpy.context.view_layer.objects.active


def activate(obj):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = obj
    if obj is not None:
        obj.select_set(True)


def settings_of(obj, gen):
    return getattr(obj, gen.module.SETTINGS)


def params_of(obj, gen):
    """物体上存的参数，转成数学层的参数对象。"""
    params = gen.params()
    settings = settings_of(obj, gen)
    for name in gen.params.__slots__:
        setattr(params, name, getattr(settings, name))
    return params


def assert_mesh(obj, gen):
    """网格与“按物体上存的参数重新生成”的结果一致，平滑着色也一致。返回顶点数。"""
    verts, faces = gen.build(params_of(obj, gen))
    mesh = obj.data
    assert len(mesh.vertices) == len(verts), \
        f"[{gen.label}] 顶点数 {len(mesh.vertices)} != 按当前参数应为的 {len(verts)}"
    assert len(mesh.polygons) == len(faces), \
        f"[{gen.label}] 面数 {len(mesh.polygons)} != 按当前参数应为的 {len(faces)}"
    for v, co in zip(mesh.vertices, verts):
        tol = 1e-5 * max(1.0, max(map(abs, co)))
        assert all(abs(v.co[i] - co[i]) < tol for i in range(3)), \
            f"[{gen.label}] 顶点 {v.index} 的位置与当前参数不符"
    for poly, face in zip(mesh.polygons, faces):
        assert tuple(poly.vertices) == tuple(face), f"[{gen.label}] 面 {poly.index} 的顶点顺序不符"
    want_smooth = settings_of(obj, gen).smooth_shade
    assert all(p.use_smooth == want_smooth for p in mesh.polygons), f"[{gen.label}] 平滑着色不符"
    return len(verts)


def change(obj, gen, name, value):
    """改一个参数：应恰好重建一次，值存下来，网格跟着变。"""
    with Counter() as counter:
        setattr(settings_of(obj, gen), name, value)
    # 只要求恰好完成一次重建：周期数或它的上限变了时，回调里还会再改一次周期数，
    # 那次改动照样会触发回调，但不会再各自重建
    assert counter.done == 1, f"[{gen.label}] 改 {name} 完成了 {counter.done} 次重建，应为 1 次"
    assert close(getattr(settings_of(obj, gen), name), value), f"[{gen.label}] {name} 没有存下来"
    assert_mesh(obj, gen)
    error = settings_of(obj, gen).rebuild_error
    assert error == "", f"[{gen.label}] 改 {name} 之后重建报错：{error}"


def expected_after_preset(settings, preset_params, kept):
    """套用预设后每个参数应有的值：默认值为底，保持项取套用前的值，再写入预设列出的项。

    周期数还要受当前基础段数允许的上限约束：参数组里存的必须已经压到上限
    （面板显示的就是存的值，不能显示一个超限的数、实际生效的却是另一个）。
    """
    properties = settings.bl_rna.properties
    want = {name: kept[name] if name in kept else properties[name].default
            for name in live.names(settings)}
    want.update(preset_params)
    if "waves_big" in want:
        big_max, small_max = ruffle_math.wave_limits(settings.base_segments, settings.transition)
        want["waves_big"] = min(want["waves_big"], big_max)
        want["waves_small"] = min(want["waves_small"], small_max)
    return want


def check_wave_limits():
    """周期数取任意整数都有效，只有上限。超过上限会被压回上限；上限随基础段数、过渡带变。"""
    print("== 周期数的上限 ==")
    assert bpy.ops.meshgen.add_ruffle_skirt(base_segments=24, body_rows=2) == {'FINISHED'}
    obj = active()
    s = settings_of(obj, SKIRT)
    change(obj, SKIRT, "waves_big", 23)            # 23 不是 48 的约数，以前会被吸到别的数上
    for name, value, cap in (("waves_big", 25, 24), ("waves_big", 999, 24),
                             ("waves_small", 49, 48), ("waves_small", 999, 48)):
        setattr(s, name, value)                     # 超过上限：压回上限
        assert getattr(s, name) == cap, f"{name} 设为 {value} 后应为 {cap}，实际是 {getattr(s, name)}"
        assert_mesh(obj, SKIRT)
    change(obj, SKIRT, "base_segments", 16)         # 基础段数变小：上限跟着变小，已存的周期数被压下来
    assert (s.waves_big, s.waves_small) == (16, 32), \
        f"基础段数改成 16 后周期数应压到 16 / 32，实际是 {s.waves_big} / {s.waves_small}"
    change(obj, SKIRT, "base_segments", 40)         # 上限变大：已有的值不跟着变
    assert (s.waves_big, s.waves_small) == (16, 32)
    change(obj, SKIRT, "transition", 'QUAD')
    change(obj, SKIRT, "base_segments", 17)         # 全四边：17 被补成 18，上限是 18 / 36
    assert ruffle_math.wave_limits(s.base_segments, s.transition) == (18, 36)
    change(obj, SKIRT, "waves_big", 18)
    change(obj, SKIRT, "transition", 'TRI')         # 改回三角过渡带：17 个顶点，18 超限，压到 17
    assert (s.waves_big, s.waves_small) == (17, 32), \
        f"过渡带改回后大周期应压到 17，实际是 {s.waves_big} / {s.waves_small}"
    assert_mesh(obj, SKIRT)
    change(obj, SKIRT, "base_segments", 12)         # 上限变成 12 / 24
    assert bpy.ops.meshgen.apply_preset(kind='SKIRT', preset='FINE') == {'FINISHED'}   # 预设里是大周期 16
    assert (s.waves_big, s.waves_small) == (12, 24), \
        f"预设里的周期数超过上限时应按上限计，实际是 {s.waves_big} / {s.waves_small}"
    assert_mesh(obj, SKIRT)
    # 用超限的周期数新建：按上限计。面板上的调整不会给出超限值，但 F9 重做、
    # 脚本调用或读旧文件都可能带来超限值，新建不能因此失败。
    # 主防线是参数组属性的回调（写入超限值的那一刻就被压回），execute 里的
    # clamp_waves 只是保底；断言落在“参数组里存的必须是压过的值”。
    objects = set(bpy.data.objects)
    assert bpy.ops.meshgen.add_ruffle_skirt(base_segments=24, body_rows=2,
                                           waves_big=30, waves_small=60) == {'FINISHED'}
    s = settings_of(active(), SKIRT)
    assert (s.waves_big, s.waves_small) == (24, 48), \
        f"新建时超限的周期数应压到上限 24 / 48，参数组里存的是 {s.waves_big} / {s.waves_small}"
    assert_mesh(active(), SKIRT)
    assert len(bpy.data.objects) == len(objects) + 1, "新建应恰好添加一个物体"
    print("  任意整数都有效；超过上限压回上限；上限随基础段数、过渡带变；预设里的周期数超限时同样处理")


def run(gen):
    label, settings_of_ = gen.label, settings_of
    print(f"== {label}：实时调参 ==")
    # --- 新建：参数存到物体上，并标记为本插件生成 ---
    assert gen.op()(**gen.low_res) == {'FINISHED'}
    obj = active()
    settings = settings_of_(obj, gen)
    assert settings.is_generated, f"[{label}] 新建的物体没有被标记为本插件生成"
    assert live.settings_attr(obj, *ATTRS) == gen.module.SETTINGS
    assert panels._owner(obj) is gen.module
    for name, value in gen.low_res.items():
        assert getattr(settings, name) == value, f"[{label}] 新建时的 {name} 没有存下来"
    verts = assert_mesh(obj, gen)
    assert gen.count(params_of(obj, gen)) == verts, f"[{label}] 顶点数估算与实际不符"
    print(f"  新建 OK：参数已存到物体上，{verts} 顶点")

    # --- 每个参数 ---
    names = live.names(settings)
    assert set(gen.varied) == set(names), (
        f"[{label}] 测试没有覆盖全部参数：缺 {sorted(set(names) - set(gen.varied))}，"
        f"多 {sorted(set(gen.varied) - set(names))}")
    for name in names:
        change(obj, gen, name, gen.varied[name])
    print(f"  逐个改动 {len(names)} 个参数：每次恰好重建一次，网格与当前参数一致")

    # --- 预设 ---
    with Counter() as counter:
        live.store(settings, gen.manual)
    assert counter.done == 0, f"[{label}] 批量写入参数的过程中不应重建网格"
    kept = {name: getattr(settings, name) for name in gen.module.PRESET_KEEP}   # 套预设时应保持的项
    properties = settings.bl_rna.properties
    assert all(name in gen.manual for name in kept), f"[{label}] 测试没有先把保持项改成非默认值"
    assert any(not close(value, properties[name].default) for value in kept.values()), \
        f"[{label}] 保持项与默认值相同，测不出“套预设时保持不变”"
    assert gen.module.regenerate(obj)       # 批量写入之后由调用方重建一次
    assert_mesh(obj, gen)
    history = []
    for _round in range(2):     # 连续套两轮，结果必须相同：预设不带着上一个预设的遗留
        snapshots = {}
        for key, meta in gen.presets.items():
            with Counter() as counter:
                assert bpy.ops.meshgen.apply_preset(kind=gen.module.KIND, preset=key) == {'FINISHED'}
            assert counter.done == 1, f"[{label}] 套预设 {key} 完成了 {counter.done} 次重建，应为 1 次"
            want = expected_after_preset(settings, meta['params'], kept)
            got = {name: getattr(settings, name) for name in live.names(settings)}
            wrong = [n for n in want if not close(got[n], want[n])]
            assert not wrong, f"[{label}] 套预设 {key} 后这些参数不对: {[(n, got[n], want[n]) for n in wrong]}"
            assert_mesh(obj, gen)
            snapshots[key] = tuple(sorted((n, repr(got[n])) for n in want))
        history.append(snapshots)
    assert history[0] == history[1], f"[{label}] 预设的结果依赖于套用顺序"
    print(f"  套用 {len(gen.presets)} 个预设：形状参数换成预设的，{len(kept)} 个保持项未被改动，结果与顺序无关")

    # --- 复制 ---
    with Counter() as counter:
        orphan = obj.copy()
    assert counter.n == 0, f"[{label}] 复制物体时不应触发任何回调"
    bpy.data.objects.remove(orphan)      # 这个副本没链进场景，用完就删，免得它占着网格的引用

    activate(obj)
    bpy.ops.object.duplicate()
    dup = active()
    assert dup != obj and live.settings_attr(dup, *ATTRS) == gen.module.SETTINGS, f"[{label}] Shift+D 的副本丢了参数"
    change(dup, gen, names[1], gen.varied[names[1]])
    assert_mesh(obj, gen)       # 原件不受影响
    bpy.data.objects.remove(dup, do_unlink=True)

    activate(obj)
    bpy.ops.object.duplicate(linked=True)
    linked = active()
    assert linked.data == obj.data and obj.data.users == 2, f"[{label}] Alt+D 的副本应与原件共用网格"
    change(linked, gen, names[1], gen.varied[names[1]])
    assert linked.data != obj.data, f"[{label}] 改链接副本的参数时不应动共用的网格"
    assert_mesh(obj, gen)
    bpy.data.objects.remove(linked, do_unlink=True)
    assert_mesh(obj, gen)
    print("  复制：Shift+D 各自独立；Alt+D 改参数时先拆开网格，原件不受影响")

    # --- 编辑模式：回调照常触发，但不碰网格 ---
    activate(obj)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'} and obj.mode == 'EDIT'
    before = [tuple(v.co) for v in obj.data.vertices]
    value = getattr(settings, names[1])
    setattr(settings, names[1], gen.varied[names[1]])
    assert [tuple(v.co) for v in obj.data.vertices] == before, f"[{label}] 编辑模式下不应改动网格"
    assert settings.rebuild_error == "", f"[{label}] 编辑模式下的改动不应报错"
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    change(obj, gen, names[1], value)
    print("  编辑模式：不碰网格、不报错；回到物体模式后恢复正常")

    # --- 形态键：拒绝重建并写明原因 ---
    obj.shape_key_add(name="Basis", from_mix=False)
    count = len(obj.data.vertices)
    setattr(settings, names[1], gen.varied[names[1]])
    assert len(obj.data.vertices) == count, f"[{label}] 带形态键时不应改动网格"
    assert "形态键" in settings.rebuild_error, f"[{label}] 应写明因为形态键而拒绝：{settings.rebuild_error}"
    obj.shape_key_clear()
    change(obj, gen, names[1], value)
    print("  形态键：拒绝重建并写明原因；去掉形态键后恢复")

    # --- 细分过高：拒绝，不留半成品 ---
    count = len(obj.data.vertices)
    name, bigger = gen.resolution
    old = getattr(settings, name)
    real_limit, live.VERTEX_LIMIT = live.VERTEX_LIMIT, count     # 把上限压到“刚好是当前的顶点数”
    try:
        setattr(settings, name, bigger)
    finally:
        live.VERTEX_LIMIT = real_limit
    assert len(obj.data.vertices) == count, f"[{label}] 细分过高时不应改动网格"
    assert "顶点数" in settings.rebuild_error, f"[{label}] 应写明因为顶点数超限而拒绝：{settings.rebuild_error}"
    change(obj, gen, name, old)
    objects, meshes = set(bpy.data.objects), len(bpy.data.meshes)
    try:
        gen.op()(**CRAZY[id(gen.module)])
        raise AssertionError(f"[{label}] 细分过高时新建应被拒绝")
    except RuntimeError as error:      # 算子报告错误时，脚本调用会抛异常；界面里是状态栏的红色提示
        assert "顶点数" in str(error), f"[{label}] 错误提示应写明原因，实际是：{error}"
    assert set(bpy.data.objects) == objects and len(bpy.data.meshes) == meshes, f"[{label}] 被拒绝的新建留下了空物体"
    print("  细分过高：拒绝重建并写明原因；新建被拒绝时不留空物体")
    return obj


def check_wrong_targets(generated):
    """对普通网格、类型不符的物体、没有选中物体时，套预设 / 解除都被拒绝，且不留痕迹。"""
    print("== 选错物体 ==")
    cube = bpy.data.objects["Cube"]
    activate(cube)
    verts = len(cube.data.vertices)
    for kind, preset in (('SHELL', 'TURBO'), ('SKIRT', 'SINGLE')):
        assert bpy.ops.meshgen.apply_preset(kind=kind, preset=preset) == {'CANCELLED'}, \
            f"对普通网格套 {kind} 预设应被拒绝"
    assert bpy.ops.meshgen.detach() == {'CANCELLED'}
    assert len(cube.data.vertices) == verts
    assert live.settings_attr(cube, *ATTRS) is None and panels._owner(cube) is None
    assert not cube.meshgen_shell.is_generated and not cube.meshgen_skirt.is_generated

    activate(generated)
    count = len(generated.data.vertices)
    other = 'SKIRT' if live.settings_attr(generated, *ATTRS) == shell_generator.SETTINGS else 'SHELL'
    assert bpy.ops.meshgen.apply_preset(kind=other, preset='SINGLE') == {'CANCELLED'}
    assert len(generated.data.vertices) == count

    activate(None)
    assert bpy.ops.meshgen.apply_preset(kind='SHELL', preset='TURBO') == {'CANCELLED'}
    assert bpy.ops.meshgen.detach() == {'CANCELLED'}
    print("  普通网格、类型不符、没有选中物体：都被拒绝，没有留下任何东西")


def check_undo(gen, name):
    print(f"== 撤销 / 重做（{gen.label}）==")
    bpy.ops.ed.undo_push(message="live check a")
    obj = bpy.data.objects[name]
    key, new = gen.probe
    old = getattr(settings_of(obj, gen), key)
    assert not close(old, new)
    setattr(settings_of(obj, gen), key, new)
    bpy.ops.ed.undo_push(message="live check b")
    obj = bpy.data.objects[name]
    assert close(getattr(settings_of(obj, gen), key), new)
    assert_mesh(obj, gen)

    assert bpy.ops.ed.undo() == {'FINISHED'}
    obj = bpy.data.objects[name]
    assert close(getattr(settings_of(obj, gen), key), old), f"[{gen.label}] 撤销后参数没有退回"
    assert_mesh(obj, gen)       # 网格跟着参数一起退回

    assert bpy.ops.ed.redo() == {'FINISHED'}
    obj = bpy.data.objects[name]
    assert close(getattr(settings_of(obj, gen), key), new), f"[{gen.label}] 重做后参数没有恢复"
    assert_mesh(obj, gen)
    print("  参数和网格一起撤销、一起重做")


def check_save_reload(items):
    print("== 存盘再打开 ==")
    path = os.path.join(tempfile.gettempdir(), "meshgen_live_check.blend")
    for gen, name in items:
        obj = bpy.data.objects[name]
        change(obj, gen, gen.probe[0], gen.probe[1])
    try:
        bpy.ops.wm.save_as_mainfile(filepath=path)
        bpy.ops.wm.open_mainfile(filepath=path)
    finally:
        for leftover in (path, path + "1"):
            if os.path.exists(leftover):
                os.remove(leftover)
    for gen, name in items:
        obj = bpy.data.objects.get(name)
        assert obj is not None, f"{name} 没有存进文件"
        assert live.settings_attr(obj, *ATTRS) == gen.module.SETTINGS, f"{name} 存盘后丢了“本插件生成”的标记"
        assert close(getattr(settings_of(obj, gen), gen.probe[0]), gen.probe[1]), f"{name} 存盘后参数丢了"
        assert_mesh(obj, gen)
        change(obj, gen, gen.probe[0], 1.1 * gen.probe[1])     # 打开文件后仍然能实时重建
    print(f"  {len(items)} 个物体：标记和参数都在，打开后仍能实时重建")


def check_detach(gen, name):
    print(f"== 解除参数关联（{gen.label}）==")
    obj = bpy.data.objects[name]
    activate(obj)
    verts = len(obj.data.vertices)
    assert bpy.ops.meshgen.detach() == {'FINISHED'}
    assert live.settings_attr(obj, *ATTRS) is None and panels._owner(obj) is None
    settings = settings_of(obj, gen)          # 重新取：解除后旧的引用可能已失效
    assert not settings.is_generated and settings.rebuild_error == ""
    assert len(obj.data.vertices) == verts, f"[{gen.label}] 解除关联不应改动网格"
    assert bpy.ops.meshgen.detach() == {'CANCELLED'}
    print("  标记和参数被清掉，网格原样保留；再解除一次被拒绝")


def check_register_cycle():
    print("== 注销 / 重注册 ==")
    for _ in range(2):
        mesh_generator.unregister()
        mesh_generator.register()
    assert bpy.types.VIEW3D_PT_mesh_generator.is_registered, "N 面板没有注册"
    assert bpy.ops.meshgen.add_ruffle_skirt(**SKIRT.low_res) == {'FINISHED'}
    change(active(), SKIRT, "ruffle_width", 0.66)
    print("  两次注销重注册后：N 面板在，新建和实时重建都正常")


def main():
    mesh_generator.register()
    shell = run(SHELL)
    skirt = run(SKIRT)
    names = [(SHELL, shell.name), (SKIRT, skirt.name)]

    check_wave_limits()
    check_wrong_targets(shell)
    check_undo(SHELL, names[0][1])
    check_save_reload(names)
    for gen, name in names:
        check_detach(gen, name)
    check_register_cycle()
    print("LIVE_CHECK_OK")


try:
    main()
except AssertionError as e:
    print(f"LIVE_CHECK_FAIL: {e}")
    sys.exit(1)
except Exception as e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    print(f"LIVE_CHECK_FAIL: {e}")
    sys.exit(1)
