#!/bin/sh
# lefthook ai 钩子自检（只读，不带 --fix / --write）。
# 只检查工作区相对 HEAD 改动的文件（含未跟踪）；ui-guard 按它自己的方式扫 src。
# 任一项失败退出非 0。
set -u

changed=$( { git diff --name-only HEAD; git ls-files --others --exclude-standard; } 2>/dev/null | sort -u )
if [ -z "$changed" ]; then
  echo "[ai-validate] 工作区无改动，跳过。"
  exit 0
fi

py_files=$(printf '%s\n' "$changed" | grep '^apps/api/.*\.py$' | grep -v '^apps/api/tests/' | grep -v '^apps/api/app/alembic/versions/' || true)
js_files=$(printf '%s\n' "$changed" | grep -E '^(apps/web-next|apps/agents|scripts)/' | grep -E '\.(js|jsx|ts|tsx|mjs|json|css)$' | grep -v 'package-lock.json' | grep -v '/\.vitest/' || true)

status=0

if [ -n "$py_files" ]; then
  echo "[ai-validate] ruff check（仅改动文件）"
  uv run ruff check $py_files || status=1
  echo "[ai-validate] 行数检查（仅改动文件）"
  python3 scripts/check_file_size.py $py_files || status=1
fi

if [ -n "$js_files" ]; then
  echo "[ai-validate] 行数检查（仅改动文件）"
  python3 scripts/check_file_size.py $js_files || status=1
  echo "[ai-validate] biome check（仅改动文件）"
  biome check $js_files || status=1
fi

echo "[ai-validate] ui-guard（扫描 web-next src）"
(cd apps/web-next && npm run lint:ui --silent) || status=1

if [ "$status" -eq 0 ]; then
  echo "[ai-validate] PASS"
else
  echo "[ai-validate] FAIL（只读检查，未自动修复）"
fi
exit $status
