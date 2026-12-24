"""共享 AI 配置的底层读写：JSON 文档与 .env 凭据文件。

只负责把文件读成字典、把字典写回文件，不含任何业务语义。
`ai_config_service` 及依赖它的 MCP / 技能 / 规则配置模块都从这里取读写能力。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.services.ai_config_validation import ConfigError

_ENV_LINE_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")


def _read_json(path: Path, default: dict) -> dict[str, Any]:
    if not path.exists():
        return default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path.name} 不是合法 JSON：{exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name} 顶层必须是对象")
    return data


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _ENV_LINE_RE.match(line)
        if match and not line.lstrip().startswith("#"):
            values[match.group(1)] = match.group(2).strip().strip('"').strip("'")
    return values


def _write_env(path: Path, values: dict[str, str]) -> None:
    """保留注释与顺序，只更新目标键；文件不存在时按模板生成。"""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    seen: set[str] = set()
    output: list[str] = []
    for line in lines:
        match = _ENV_LINE_RE.match(line)
        if match and not line.lstrip().startswith("#"):
            key = match.group(1)
            if key in values:
                output.append(f"{key}={values[key]}")
                seen.add(key)
            else:
                output.append(line)
        else:
            output.append(line)
    for key, value in values.items():
        if key not in seen:
            output.append(f"{key}={value}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")
    # .env 里有 API key：只给属主读写。write_text 会按 umask 建出 0644，
    # 与同目录 auth.json / models-store.json 的 0600 不一致，这里显式收紧。
    try:
        path.chmod(0o600)
    except OSError:
        pass  # 非 POSIX 或权限受限时不影响主流程
