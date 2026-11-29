"""实时参数的公共机制：参数存在物体上的属性组里，一改动就原地重建网格。

- 属性定义只有一份（各生成器的 xxx_props），算子（添加菜单、F9 面板）与
  物体上的参数组（N 面板）共用，名字、默认值、范围、提示文字不会各写一套。
- 参数组里有一个隐藏标记 is_generated，只有标记为真的物体才被认作“本插件生成的”。
  Blender 5.2 里属性组不出现在物体的自定义属性中（keys() / get() / in 都查不到，
  del 也删不掉），所以不能靠“有没有这个属性”来判断；解除关联只清标记，
  不用 property_unset（实测它会把 Blender 崩掉，见 detach 的注释）。
"""

import contextlib

from bpy.props import BoolProperty, StringProperty

VERTEX_LIMIT = 2_000_000   # 实时重建的顶点数上限，防止手输一个很大的细分把 Blender 卡死
INTERNAL = ("is_generated", "rebuild_error")   # 参数组里本插件加的内部属性，不是生成器的参数
BUILTIN = ("rna_type", "name")                 # Blender 给每个属性组自带的属性
_SUSPEND = 0               # 大于 0 时属性改动不触发重建（批量写入用）
_MISSING = object()


def internal_props():
    """参数组里的内部属性：生成标记，以及最近一次重建失败的原因。"""
    return {
        'is_generated': BoolProperty(default=False, options={'HIDDEN'}),
        'rebuild_error': StringProperty(default="", options={'HIDDEN'}),
    }


def names(settings):
    """参数组里由生成器定义的参数名（不含 Blender 自带的和本插件的内部属性）。"""
    return [name for name in settings.bl_rna.properties.keys()
            if name not in BUILTIN and name not in INTERNAL]


@contextlib.contextmanager
def suspended():
    """这段时间里的属性改动不触发重建。"""
    global _SUSPEND
    _SUSPEND += 1
    try:
        yield
    finally:
        _SUSPEND -= 1


def _lookup(values, name):
    if isinstance(values, dict):
        return values.get(name, _MISSING)
    return getattr(values, name, _MISSING)


def store(settings, values):
    """把 values（算子实例或字典）里同名的参数批量写进参数组，中途不触发重建。"""
    with suspended():
        for name in names(settings):
            value = _lookup(values, name)
            if value is not _MISSING:
                setattr(settings, name, value)


def attach(obj, attr, values):
    """把参数存到物体上并打上标记，之后 N 面板会显示它的参数。"""
    settings = getattr(obj, attr)
    store(settings, values)
    settings.is_generated = True
    return settings


def detach(obj, *attrs):
    """去掉物体上的参数关联。之后它是普通网格，不再随参数重建。

    只清标记与重建错误（网格参数留在组里，无害且旧引用读写安全）。
    不要用 property_unset：实测 5.2 里它销毁底层 IDProperty 组，
    之后访问任何旧 PropertyGroup 引用会直接把 Blender 崩掉
    （EXCEPTION_ACCESS_VIOLATION，悬垂指针）。
    """
    for attr in attrs:
        settings = getattr(obj, attr)
        if settings.is_generated:
            settings.is_generated = False
            settings.rebuild_error = ""


def settings_attr(obj, *attrs):
    """物体上存着哪个参数组（属性名）；不是本插件生成的返回 None。

    只读标记，不会在无关物体上留下任何东西。
    """
    if obj is None or obj.type != 'MESH':
        return None
    for attr in attrs:
        if getattr(obj, attr).is_generated:
            return attr
    return None


def preset_values(settings, preset_params, keep):
    """套用预设后的参数：默认值为底，保留尺寸 / 细分等非形状设置，再写入预设列出的项。

    不采用“当前值 + 预设”：那样预设会带着上一个预设遗留的形状参数
    （比如从鹦鹉螺切回蝾螺时截面还是圆形），结果不确定。
    """
    properties = settings.bl_rna.properties
    values = {name: properties[name].default for name in names(settings) if name not in keep}
    values.update(preset_params)
    return values


def rebuild(obj, attr, param_class, build, count):
    """按物体上存的参数原地重建网格。返回是否重建了。

    param_class 的属性名与参数组的参数名相同，所以按名字逐个取值即可。
    count(params) 估算顶点数，在开始计算之前拦住过高的细分。
    """
    if _SUSPEND or obj is None or obj.type != 'MESH' or obj.mode != 'OBJECT':
        return False      # 编辑 / 雕刻等模式下不能从 Python 改网格，面板会提示先回到物体模式
    settings = getattr(obj, attr)
    params = param_class()
    for name in param_class.__slots__:
        setattr(params, name, getattr(settings, name))
    try:
        total = count(params)
        if total > VERTEX_LIMIT:
            raise RuntimeError("顶点数约 {:,}，超过上限 {:,}，没有重建".format(total, VERTEX_LIMIT))
        verts, faces = build(params)
        mesh = obj.data
        if mesh.shape_keys is not None:
            raise RuntimeError("网格带形态键，不能实时重建；请先解除参数关联")
        if mesh.users > 1:
            # 链接复制（Alt+D）的物体共用一份网格：先拆开，只改这一个
            mesh = obj.data = mesh.copy()
        mesh.clear_geometry()
        mesh.from_pydata(verts, [], faces)
        mesh.validate()
        mesh.update()
        # smooth_shade 是可选参数：蝴蝶结、多角星这类实体不定义它，默认平滑
        smooth = getattr(settings, 'smooth_shade', True)
        for poly in mesh.polygons:
            poly.use_smooth = smooth
    except Exception as error:  # noqa: BLE001 - 任何失败都要显示在面板上，而不是让回调抛错
        settings.rebuild_error = str(error)
        return False
    settings.rebuild_error = ""
    return True


def make_update(attr, param_class, build, count):
    """参数组的改动回调：哪个物体的参数变了，就重建哪个物体的网格。"""
    def update(self, context):
        rebuild(self.id_data, attr, param_class, build, count)
    return update
