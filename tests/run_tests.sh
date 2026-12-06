#!/usr/bin/env bash
# 在隔离环境里跑全部冒烟测试，不会触碰真实 Blender 用户配置（见 AGENTS.md）。
# 用法：bash tests/run_tests.sh [--render]    加 --render 一并渲染预览图。
set -euo pipefail

cd "$(dirname "$0")/.."
BLENDER_BIN="${BLENDER_BIN:-D:/SOFTWEAR/blender-5.2-stock/blender.exe}"
ROOT="$(pwd -W)"   # Windows 风格路径，Blender 才认

# BLENDER_USER_* 指向不存在的目录时会被静默忽略，所以必须先建目录
mkdir -p .blender_test/scripts .blender_test/config .blender_test/extensions
export BLENDER_USER_SCRIPTS="$ROOT/.blender_test/scripts"
export BLENDER_USER_CONFIG="$ROOT/.blender_test/config"
export BLENDER_USER_EXTENSIONS="$ROOT/.blender_test/extensions"

# Blender 对未捕获的 Python 异常默认返回 0，必须用 --python-exit-code 才会返回非零
run() { "$BLENDER_BIN" --background --factory-startup --python-exit-code 1 --python "$@"; }

run tests/icon_check.py
run tests/panel_check.py
run tests/smoke_test.py
run tests/geometry_check.py
run tests/bow_star_smoke_test.py
run tests/gem_smoke_test.py
run tests/fan_umbrella_smoke_test.py
run tests/solid4_smoke_test.py
run tests/glasses_smoke_test.py
run tests/pumpkin_smoke_test.py
run tests/wave_smoke_test.py
run tests/hotreload_check.py
run tests/live_check.py

if [[ "${1:-}" == "--render" ]]; then
  run tests/render_preview.py
  run tests/render_solid4.py
  run tests/render_glasses.py
  run tests/render_pumpkin.py
fi

echo "ALL_TESTS_DONE"
