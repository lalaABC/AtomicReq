#!/usr/bin/env python3
"""file-size 钩子：防上帝文件——新文件不超过 400 行，老文件不许变长。

用法: python3 scripts/check_file_size.py <文件> [<文件> ...]
范围:
- apps/api 下的 .py，排除 apps/api/tests/ 与 apps/api/app/alembic/versions/
  （历史迁移与测试不在此约束内）；
- apps/web-next/src 与 apps/agents 下的 .ts/.tsx/.js/.jsx/.mjs/.cjs，排除测试文件、
  类型声明（.d.ts）与构建产物。

每个文件的上限 = max(400, 该文件在 HEAD 中的行数）：
- 新文件（HEAD 中没有）：上限 400；
- 老文件在 HEAD 中不超过 400 行：上限 400；
- 老文件在 HEAD 中超过 400 行：上限即 HEAD 行数——可以改、可以变短，不许变长。
重命名（git 识别为 rename）不算新文件，沿用旧路径在 HEAD 中的行数。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

MAX_LINES = 400
PY_EXCLUDE_PREFIXES = ("apps/api/tests/", "apps/api/app/alembic/versions/")
JS_ROOTS = ("apps/web-next/src/", "apps/agents/")
JS_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
JS_EXCLUDE_PARTS = {"test", "tests", "__tests__", "node_modules", "dist", ".vitest"}


def in_scope(rel: str) -> bool:
    """路径是否受行数约束；不受约束的一律跳过。"""
    path = Path(rel)
    if rel.startswith("apps/api/") and path.suffix == ".py":
        return not rel.startswith(PY_EXCLUDE_PREFIXES)
    if rel.startswith(JS_ROOTS) and path.suffix in JS_SUFFIXES:
        if set(path.parts) & JS_EXCLUDE_PARTS:
            return False
        name = path.name
        return not (name.endswith(".d.ts") or ".test." in name or ".spec." in name)
    return False


def _rename_map() -> dict[str, str]:
    """暂存区中的重命名：{新路径: 旧路径}。"""
    result = subprocess.run(
        ["git", "diff", "--cached", "-M", "--name-status"],
        capture_output=True,
        text=True,
    )
    renames: dict[str, str] = {}
    for line in result.stdout.splitlines():
        parts = line.split("\t")
        if parts[0].startswith("R") and len(parts) == 3:
            renames[parts[2]] = parts[1]
    return renames


def _head_lines(path: str) -> int | None:
    """路径在 HEAD 中的行数；HEAD 中没有该文件（新文件）返回 None。"""
    result = subprocess.run(
        ["git", "show", f"HEAD:{path}"],
        capture_output=True,
    )
    if result.returncode != 0:
        return None
    return len(result.stdout.decode("utf-8", errors="replace").splitlines())


def main(argv: list[str]) -> int:
    renames = _rename_map()
    offenders: list[str] = []
    for raw in argv:
        path = Path(raw)
        rel = path.as_posix()
        if not path.is_file() or not in_scope(rel):
            continue
        head_lines = _head_lines(renames.get(rel, rel))
        limit = MAX_LINES if head_lines is None else max(MAX_LINES, head_lines)
        line_count = len(path.read_text(encoding="utf-8", errors="replace").splitlines())
        if line_count > limit:
            offenders.append(f"  {rel}: {line_count} 行 (上限 {limit})")
    if offenders:
        print(
            "file-size: 以下文件超出行数上限"
            "（新文件不超过 400 行，老文件不许变长），请按业务职责拆分模块：",
            file=sys.stderr,
        )
        print("\n".join(offenders), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
