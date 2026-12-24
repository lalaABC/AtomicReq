"""提示词版本：每次发布把正文存成一份不可改的版本，可查看、对比与恢复。

版本放在 AI_CONFIG_DIR/prompt-history/<提示词 id>/，与 skills-state.json 同属本机配置，不入库。
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.prototype import paths
from app.services.ai_config_validation import ConfigError

HISTORY_DIR = paths.AI_CONFIG_DIR / "prompt-history"
MAX_VERSIONS = 50

# 版本 id 形如 20261217T093000123456Z-1a2b3c4d；只放行这个形状，天然挡住路径穿越。
# 带微秒是为了同一秒内多次发布也能按文件名排出先后。
_VERSION_RE = re.compile(r"^(\d{8}T\d{6}\d{6}Z)-([0-9a-f]{8})$")


def _dir(prompt_id: str) -> Path:
    return HISTORY_DIR / prompt_id


def _files(prompt_id: str) -> list[Path]:
    directory = _dir(prompt_id)
    if not directory.is_dir():
        return []
    return sorted(directory.glob("*.md"), reverse=True)


def _row(path: Path) -> dict[str, Any]:
    match = _VERSION_RE.fullmatch(path.stem)
    if not match:
        raise ConfigError(f"历史版本文件名异常：{path.name}")
    stamp = datetime.strptime(match.group(1), "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)
    return {"versionId": path.stem, "sha8": match.group(2), "savedAt": stamp.isoformat()}


def list_versions(prompt_id: str) -> list[dict[str, Any]]:
    """按时间倒序列出历史版本。"""
    return [_row(path) for path in _files(prompt_id)]


def latest_version(prompt_id: str) -> dict[str, Any] | None:
    """最新一份版本；还没有任何版本时返回 None。"""
    files = _files(prompt_id)
    return _row(files[0]) if files else None


def append(prompt_id: str, content: str) -> dict[str, Any]:
    """发布时调用：把新正文存成一份版本；超出上限就删最旧的。"""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()[:8]
    target = _dir(prompt_id) / f"{stamp}-{digest}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    for old in _files(prompt_id)[MAX_VERSIONS:]:
        old.unlink()
    return _row(target)


def read_version(prompt_id: str, version_id: str) -> dict[str, Any]:
    if not _VERSION_RE.fullmatch(str(version_id or "")):
        raise ConfigError("历史版本标识不合法")
    path = _dir(prompt_id) / f"{version_id}.md"
    if not path.is_file():
        raise ConfigError(f"历史版本不存在：{version_id}")
    content = path.read_text(encoding="utf-8")
    return {**_row(path), "content": content, "charCount": len(content)}
