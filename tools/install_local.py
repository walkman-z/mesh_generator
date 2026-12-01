"""把已提交的插件装进本机 Blender 的用户目录，只新增或替换 mesh_generator 这一个目录。

用法（仓库根目录，系统 Python 3，不需要 Blender）：
  python tools/install_local.py            安装或更新到 HEAD 提交的版本
  python tools/install_local.py --check    只检查已安装的版本与 HEAD 是否一致

安全约定（见 AGENTS.md）：
- 只动 <用户 scripts>/addons/mesh_generator，不覆盖、不删除其他任何文件；
- 不启动 Blender，不读写 userpref.blend。“启用”的状态记在 userpref.blend 里，
  留给用户在自己的 Blender 里勾选，由 Blender 自己保存偏好；
- 安装前后对 config/ 目录下的所有文件做哈希比对，任何既有文件变了都会报错。
"""

import argparse
import hashlib
import io
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PKG = "mesh_generator"
OUR_MODULES = ("shell_math.py", "shell_generator.py", "ruffle_math.py", "skirt_generator.py")

# AppData 下的 Blender\\5.2 是指向这里的符号链接；三个 Blender 共用这一份配置
DEFAULT_SCRIPTS_DIR = r"D:\SOFTWEAR\blender-userdata-5.2\scripts"


def fail(message):
    print("安装中止：" + message)
    sys.exit(1)


def head_archive():
    """HEAD 提交里的插件包（zip 字节）。工作区有未提交改动时拒绝安装。"""
    dirty = subprocess.run(["git", "status", "--porcelain", "--", PKG],
                           cwd=REPO, capture_output=True, check=True).stdout.strip()
    if dirty:
        fail(f"{PKG}/ 有未提交的改动，先提交（或 stash）再安装，避免装进去的是没入库的版本。")
    return subprocess.run(["git", "archive", "--format=zip", "HEAD", PKG],
                          cwd=REPO, capture_output=True, check=True).stdout


def stage(zip_bytes, root):
    """把插件包解到 root 下，返回解出来的插件目录。"""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            dest = (root / member.filename).resolve()
            if root.resolve() not in dest.parents:
                fail(f"插件包里有越界路径：{member.filename}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.read(member))
    return root / PKG


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def digests(root):
    """目录下所有文件的 相对路径 -> sha256（忽略 __pycache__）。"""
    out = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            out[path.relative_to(root).as_posix()] = sha256(path)
    return out


def snapshot(root):
    """目录下所有文件的 相对路径 -> (大小, sha256)，用于确认既有文件没被动过。"""
    out = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = (path.stat().st_size, sha256(path))
    return out


def is_ours(path):
    """目标目录确实是本插件（而不是别人的同名目录）才允许替换。

    认我们自己的模块文件，不只认 __init__.py 的内容：以后即使改了算子前缀、
    改成扩展包格式，或者 __init__.py 损坏了，旧版本照样能被认出来并更新。
    """
    if not (path / "__init__.py").is_file():
        return False
    return sum((path / name).is_file() for name in OUR_MODULES) >= 2


def differences(installed, wanted):
    """两份 相对路径 -> sha256 之间的差异描述。"""
    names = set(installed) ^ set(wanted)
    names |= {k for k in installed if k in wanted and installed[k] != wanted[k]}
    return "; ".join(sorted(names))


def read_version(pkg_dir):
    """从 __init__.py 里读 bl_info 的 version，返回 "0.10.0" 这样的字符串。"""
    import re
    init = Path(pkg_dir) / "__init__.py"
    if not init.is_file():
        return "?"
    text = init.read_text(encoding="utf-8")
    m = re.search(r'"version":\s*\((\d+),\s*(\d+),\s*(\d+)\)', text)
    return ".".join(m.groups()) if m else "?"


def main():
    parser = argparse.ArgumentParser(description="把网格生成器装进本机 Blender 的用户目录")
    parser.add_argument("--check", action="store_true", help="只检查已安装版本与 HEAD 是否一致")
    parser.add_argument("--scripts-dir", default=DEFAULT_SCRIPTS_DIR,
                        help="Blender 用户 scripts 目录（默认为本机实际位置）")
    args = parser.parse_args()

    scripts_dir = Path(args.scripts_dir)
    addons_dir = scripts_dir / "addons"
    target = addons_dir / PKG
    if not addons_dir.is_dir():
        fail(f"找不到 addons 目录：{addons_dir}")
    config_dir = scripts_dir.parent / "config"

    staging = Path(tempfile.mkdtemp(prefix="meshgen_stage_"))
    try:
        staged = stage(head_archive(), staging)
        wanted = digests(staged)
        print(f"HEAD 版本：{read_version(staged)}（{len(wanted)} 个文件）")

        if args.check:
            if not target.is_dir():
                fail(f"尚未安装：{target}")
            installed = digests(target)
            if installed == wanted:
                print(f"CHECK_OK 已安装版本与 HEAD 一致（{read_version(target)}）：{target}")
                return
            fail("已安装版本与 HEAD 不一致：" + differences(installed, wanted))

        before = snapshot(config_dir) if config_dir.is_dir() else {}
        print(f"安装前 config/ 共 {len(before)} 个文件，已记录哈希")

        existed = target.exists()
        old_version = read_version(target) if existed else "?"
        new_version = read_version(staged)
        backup = None
        if existed:
            if not is_ours(target):
                fail(f"{target} 已存在且不是本插件，不覆盖。")
            # 先把旧版本整个挪到配置目录之外，后面任何一步失败都原样放回
            backup = Path(tempfile.mkdtemp(prefix="meshgen_backup_")) / PKG
            shutil.move(str(target), str(backup))
        try:
            shutil.copytree(staged, target)
            installed = digests(target)
            if installed != wanted:
                raise RuntimeError("安装后的文件与 HEAD 不一致：" + differences(installed, wanted))
        except Exception:
            if backup is not None and backup.exists() and not target.exists():
                shutil.move(str(backup), str(target))
                print("出错，已把原版本放回。")
            raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    after = snapshot(config_dir) if config_dir.is_dir() else {}
    touched = sorted(k for k in before if after.get(k) != before[k]) + sorted(set(after) - set(before))
    if touched:
        fail("config/ 目录下的文件发生了变化，请检查：" + "; ".join(touched))

    if backup is not None:
        shutil.rmtree(backup.parent)
    print(f"INSTALL_OK {'更新' if existed else '安装'}完成：{target}")
    print(f"  版本 {old_version} -> {new_version}" if existed and old_version != new_version
          else f"  版本 {new_version}" + ("（与安装前相同，确认这次改动是否该升版本号）"
                                          if existed else ""))
    print(f"  {len(installed)} 个文件与 HEAD 逐一一致")
    print("  config/ 目录下的既有文件全部未变，没有新增文件")
    if existed:
        print("  正开着的 Blender 用的还是旧代码：重启（或按 F3 搜 Reload Scripts）才会用上新版本")
    else:
        print("  还没启用：请在 Blender 的 编辑 > 偏好设置 > 插件 里搜索“网格生成器”并勾选")


if __name__ == "__main__":
    main()
