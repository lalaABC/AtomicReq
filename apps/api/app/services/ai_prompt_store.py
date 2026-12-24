"""提示词正文与草稿：菜单只改草稿，发布之后才落到智能体读取的已发布文件。

已发布正文在 AI_CONFIG_DIR/prompts/<提示词 id>.md，智能体只读这里；草稿在
AI_CONFIG_DIR/prompt-drafts/<提示词 id>.md；历次发布版本在 prompt-history/。
源码 apps/agents/<智能体>/prompts 下的文件只是出厂默认：已发布文件缺失时导入一次，
之后菜单改动不再进源码树。
"""

from __future__ import annotations

import difflib
import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.prototype import paths
from app.services import ai_prompt_history
from app.services.ai_config_validation import ConfigError
from app.services.ai_prompt_specs import prompt_meta, validate_prompt_content

PUBLISHED_DIR = paths.AI_CONFIG_DIR / "prompts"
DRAFT_DIR = paths.AI_CONFIG_DIR / "prompt-drafts"
# 出厂默认：提示词 id → 源码里的提示词目录。顺序就是菜单里的展示顺序。
SEED_DIRS: dict[str, Path] = {
    "requirement": paths.AGENT_CODE_DIR / "requirement-agent" / "prompts",
    "system": paths.AGENT_CODE_DIR / "prototype-agent" / "prompts",
    "prototype-mobile": paths.AGENT_CODE_DIR / "prototype-agent" / "prompts",
    "prototype-admin": paths.AGENT_CODE_DIR / "prototype-agent" / "prompts",
    "prototype-screen": paths.AGENT_CODE_DIR / "prototype-agent" / "prompts",
    "growth": paths.AGENT_CODE_DIR / "growth-agent" / "prompts",
    "asset-copilot": paths.AGENT_CODE_DIR / "growth-agent" / "prompts",
    "closure-review": paths.AGENT_CODE_DIR / "closure-review-agent" / "prompts",
    "estimate": paths.AGENT_CODE_DIR / "estimate-agent" / "prompts",
    "requirement-document": paths.AGENT_CODE_DIR / "requirement-document-agent" / "prompts",
}


def _write(path: Path, text: str) -> None:
    """先写临时文件再改名，智能体随时读已发布文件都不会读到半截内容。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _published(prompt_id: str) -> str:
    """已发布正文；文件缺失时从源码导入，手工改过（或还没有版本记录）时补一份版本。"""
    if prompt_id not in SEED_DIRS:
        raise ConfigError(f"未知的提示词：{prompt_id}")
    target = PUBLISHED_DIR / f"{prompt_id}.md"
    if not target.is_file():
        seed = SEED_DIRS[prompt_id] / f"{prompt_id}.md"
        if not seed.is_file():
            raise ConfigError(f"提示词缺失，出厂默认文件也不存在：{seed}")
        _write(target, seed.read_text(encoding="utf-8"))
    text = target.read_text(encoding="utf-8")
    latest = ai_prompt_history.latest_version(prompt_id)
    if latest is None or latest["sha8"] != hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]:
        ai_prompt_history.append(prompt_id, text)
    return text


def _item(prompt_id: str) -> dict[str, Any]:
    text = _published(prompt_id)
    latest = ai_prompt_history.latest_version(prompt_id) or {}
    draft_path = DRAFT_DIR / f"{prompt_id}.md"
    draft = draft_path.read_text(encoding="utf-8") if draft_path.is_file() else None
    meta = prompt_meta(prompt_id)
    return {
        "id": prompt_id,
        "filename": f"{prompt_id}.md",
        "agentName": meta.get("agentName", prompt_id),
        "title": meta.get("title", f"{prompt_id} 提示词规范"),
        "scope": meta.get("scope", "自定义智能体规范"),
        "content": text,
        "charCount": len(text),
        "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "versionId": latest.get("versionId"),
        "publishedAt": latest.get("savedAt"),
        "draft": draft,
        "draftUpdatedAt": (
            datetime.fromtimestamp(draft_path.stat().st_mtime, tz=UTC).isoformat()
            if draft is not None
            else None
        ),
    }


def ensure_all() -> None:
    """启动时把六份提示词的已发布文件准备好，智能体第一次运行就能读到。"""
    for prompt_id in SEED_DIRS:
        _published(prompt_id)


def list_prompts() -> list[dict[str, Any]]:
    return [_item(prompt_id) for prompt_id in SEED_DIRS]


def get_prompt(prompt_id: str) -> dict[str, Any]:
    return _item(prompt_id)


def published_text(prompt_id: str) -> str:
    return _published(prompt_id)


def save_draft(prompt_id: str, content: str) -> dict[str, Any]:
    """只存草稿，智能体继续用已发布版本；内容与已发布一致时草稿自动清掉。"""
    text = _published(prompt_id)
    clean = validate_prompt_content(prompt_id, content)
    path = DRAFT_DIR / f"{prompt_id}.md"
    if clean == text:
        path.unlink(missing_ok=True)
    else:
        _write(path, clean)
    return _item(prompt_id)


def discard_draft(prompt_id: str) -> dict[str, Any]:
    _published(prompt_id)
    (DRAFT_DIR / f"{prompt_id}.md").unlink(missing_ok=True)
    return _item(prompt_id)


def publish(prompt_id: str, content: str) -> dict[str, Any]:
    """把内容发布成新版本：先记版本，再替换已发布文件，最后清掉草稿。"""
    text = _published(prompt_id)
    clean = validate_prompt_content(prompt_id, content)
    if clean == text:
        raise ConfigError("内容和当前已发布的版本一样，不用发布")
    ai_prompt_history.append(prompt_id, clean)
    _write(PUBLISHED_DIR / f"{prompt_id}.md", clean)
    (DRAFT_DIR / f"{prompt_id}.md").unlink(missing_ok=True)
    return _item(prompt_id)


def restore(prompt_id: str, version_id: str) -> dict[str, Any]:
    """把某个历史版本重新发布；原版本原样保留，恢复本身也是一次发布。"""
    version = ai_prompt_history.read_version(prompt_id, version_id)
    return publish(prompt_id, version["content"])


def diff_with_published(prompt_id: str, version_id: str) -> dict[str, Any]:
    """某个历史版本与当前已发布正文的逐行差异。"""
    version = ai_prompt_history.read_version(prompt_id, version_id)
    lines = difflib.unified_diff(
        version["content"].splitlines(),
        _published(prompt_id).splitlines(),
        fromfile=f"历史版本 {version['sha8']}",
        tofile="当前已发布",
        lineterm="",
    )
    return {**version, "diff": "\n".join(lines)}
