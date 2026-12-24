"""Skill 规范历史版本：保存或删除前把技能目录里的全部规范文件存一份快照，可查看与恢复。

快照放在 AI_CONFIG_DIR/skill-history/<智能体 id>/<技能 id>/，与提示词历史同属本机配置，不入库。
菜单里的三个历史接口（列表、读取、恢复）也在这里；归属解析仍归 ai_skills。
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.prototype import paths
from app.services.ai_config_validation import ConfigError

HISTORY_DIR = paths.AI_CONFIG_DIR / "skill-history"
MAX_VERSIONS = 50

# 版本 id 形如 20261217T093000123456Z-1a2b3c4d；只放行这个形状，天然挡住路径穿越。
# 带微秒是为了同一秒内多次保存也能按文件名排出先后。
_VERSION_RE = re.compile(r"^(\d{8}T\d{6}\d{6}Z)-([0-9a-f]{8})$")


def _dir(agent_id: str, skill_id: str) -> Path:
    return HISTORY_DIR / agent_id / skill_id


def _files(agent_id: str, skill_id: str) -> list[Path]:
    directory = _dir(agent_id, skill_id)
    if not directory.is_dir():
        return []
    return sorted(directory.glob("*.json"), reverse=True)


def _row(path: Path) -> dict[str, Any]:
    match = _VERSION_RE.fullmatch(path.stem)
    if not match:
        raise ConfigError(f"历史版本文件名异常：{path.name}")
    stamp = datetime.strptime(match.group(1), "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)
    return {"versionId": path.stem, "sha8": match.group(2), "savedAt": stamp.isoformat()}


def list_versions(agent_id: str, skill_id: str) -> list[dict[str, Any]]:
    """按时间倒序列出历史版本。"""
    return [_row(path) for path in _files(agent_id, skill_id)]


def _dump(files: dict[str, str]) -> str:
    return json.dumps(files, ensure_ascii=False, sort_keys=True)


def _skill_files(skill_dir: Path) -> dict[str, str]:
    """技能目录里现有的全部规范文件（相对路径 → 正文）；目录不存在时为空。"""
    if not skill_dir.is_dir():
        return {}
    return {
        md.relative_to(skill_dir).as_posix(): md.read_text(encoding="utf-8")
        for md in sorted(skill_dir.rglob("*.md"))
    }


def snapshot(agent_id: str, skill_id: str, skill_dir: Path) -> None:
    """保存或删除前调用：把目录里的旧规范存成快照；与最近一份相同则不重复存。"""
    files = _skill_files(skill_dir)
    if not files:
        return
    existing = _files(agent_id, skill_id)
    digest = hashlib.sha256(_dump(files).encode("utf-8")).hexdigest()[:8]
    if existing and _row(existing[0])["sha8"] == digest:
        return
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    target = _dir(agent_id, skill_id) / f"{stamp}-{digest}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_dump(files), encoding="utf-8")
    for old in existing[MAX_VERSIONS - 1 :]:
        old.unlink()


def read_version(agent_id: str, skill_id: str, version_id: str) -> dict[str, Any]:
    if not _VERSION_RE.fullmatch(str(version_id or "")):
        raise ConfigError("历史版本标识不合法")
    path = _dir(agent_id, skill_id) / f"{version_id}.json"
    if not path.is_file():
        raise ConfigError(f"历史版本不存在：{version_id}")
    files = json.loads(path.read_text(encoding="utf-8"))
    return {
        **_row(path),
        "files": [
            {"filename": name, "content": text, "charCount": len(text)}
            for name, text in sorted(files.items())
        ],
    }


def restore(agent_id: str, skill_id: str, skill_dir: Path, version_id: str) -> None:
    """把技能目录恢复到某个历史版本：先给当前内容留快照，再按快照写回并删掉多余文件。"""
    version = read_version(agent_id, skill_id, version_id)
    snapshot(agent_id, skill_id, skill_dir)
    wanted = {f["filename"]: f["content"] for f in version["files"]}
    root = skill_dir.resolve()
    if skill_dir.is_dir():
        for old in sorted(skill_dir.rglob("*.md")):
            if old.relative_to(skill_dir).as_posix() not in wanted:
                old.unlink()
    for name, text in wanted.items():
        target = (skill_dir / name).resolve()
        if not target.is_relative_to(root):
            raise ConfigError(f"历史版本里的文件名越界：{name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def list_skill_versions(skill_id: str, agent_id: str) -> list[dict[str, Any]]:
    """按时间倒序列出某技能的历史版本。"""
    # 函数内导入：保存时 ai_skills 要调本模块的 snapshot，顶层互相导入会成环。
    from app.services import ai_skills

    sid, owner, _ = ai_skills.skill_target(skill_id, agent_id)
    return list_versions(owner, sid)


def read_skill_version(skill_id: str, agent_id: str, version_id: str) -> dict[str, Any]:
    """读取某个历史版本的全部规范文件。"""
    from app.services import ai_skills

    sid, owner, _ = ai_skills.skill_target(skill_id, agent_id)
    return read_version(owner, sid, version_id)


def restore_skill_version(skill_id: str, agent_id: str, version_id: str) -> dict[str, Any]:
    """把技能目录恢复到某个历史版本；恢复前的内容会先存成快照。"""
    from app.services import ai_skills

    sid, owner, skill_dir = ai_skills.skill_target(skill_id, agent_id)
    restore(owner, sid, skill_dir, version_id)
    for item in ai_skills.list_skills():
        if item["agentId"] == owner and item["id"] == sid:
            return item
    raise ConfigError(f"恢复 Skill 失败：{sid}")
