"""智能体中心的 Skill 规范管理。

技能按智能体分目录存放在 apps/agents/<智能体>/skills，共用技能在 apps/agents/shared/skills；
启用状态记在 AI_CONFIG_DIR/skills-state.json，格式为「智能体 → 技能 → 开关」。
提示词正文、草稿与版本在 ai_prompt_store。
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from app.prototype import paths
from app.services import ai_skill_history
from app.services.ai_config_store import _read_json, _write_json
from app.services.ai_config_validation import ConfigError

# 智能体 id 即 apps/agents 下的目录名；shared 放所有智能体共用的技能。
SHARED_AGENT_ID = "shared"
AGENTS: dict[str, str] = {
    "requirement-agent": "需求装配智能体",
    "prototype-agent": "原型规划智能体",
    "prototype-mobile-agent": "移动端原型智能体",
    "prototype-admin-agent": "PC 管理后台原型智能体",
    "prototype-screen-agent": "数据大屏原型智能体",
    "growth-agent": "资产成长智能体",
    "closure-review-agent": "闭环审核智能体",
    "estimate-agent": "工时估算智能体",
    "requirement-document-agent": "需求文档智能体",
}
SHARED_AGENT_NAME = "共用技能"

SKILLS_STATE_PATH = paths.AI_CONFIG_DIR / "skills-state.json"

_SAFE_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
# 规范文件名：最多带两层子目录（如 v1/SKILL.md），每段以字母或数字开头，天然挡住 .. 越界。
_SAFE_MD_PATH_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}(?:/[A-Za-z0-9][A-Za-z0-9._-]{0,63}){0,2}\.md$"
)


def _ensure_contained(base: Path, target: Path) -> Path:
    resolved_base = base.resolve()
    resolved_target = target.resolve()
    if resolved_base != resolved_target and resolved_base not in resolved_target.parents:
        raise ConfigError("非法路径：禁止越界访问目录")
    return resolved_target


def _iso_mtime(path: Path) -> str:
    from datetime import UTC, datetime

    return datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).isoformat()


# 旧版原型技能目录曾以 gov-* 命名。目录重命名为 ui-* 后，已持久化的停用
# 开关必须继续生效；新 key 存在时以新配置为准，旧 key 只做读取回退。
_LEGACY_SKILL_IDS: dict[str, str] = {
    "gov-admin": "ui-admin",
    "gov-mobile": "ui-mobile",
    "gov-screen": "ui-screen",
}
# 内置视觉技能带版本子目录，菜单里只能改已有文件，防止在技能根目录写出没人加载的孤儿文件。
_BUILTIN_VISUAL_SKILL_IDS = frozenset(_LEGACY_SKILL_IDS.values())


def _canonical_skill_id(skill_id: str) -> str:
    """把旧技能 id 解析为当前规范名；未知 id 原样返回。"""
    return _LEGACY_SKILL_IDS.get(skill_id, skill_id)


def _normalize_bucket(raw: dict) -> dict[str, bool]:
    """桶内规范化：把 gov-* 开关平移为 ui-*，并让新 key 覆盖旧 key。"""
    state = {
        str(key): bool(value) for key, value in raw.items() if str(key) not in _LEGACY_SKILL_IDS
    }
    for legacy, canonical in _LEGACY_SKILL_IDS.items():
        if canonical not in state and legacy in raw:
            state[canonical] = bool(raw[legacy])
    return state


def _normalize_skills_state(raw: dict) -> dict[str, dict[str, bool]]:
    """规范化「智能体 → 技能 → 开关」；旧版扁平「技能 → 开关」整体按 shared 处理。"""
    state: dict[str, dict[str, bool]] = {}
    legacy: dict[str, bool] = {}
    for key, value in raw.items():
        if isinstance(value, dict):
            state[str(key)] = _normalize_bucket(value)
        else:
            legacy[str(key)] = bool(value)
    if legacy:
        state[SHARED_AGENT_ID] = {
            **_normalize_bucket(legacy),
            **state.get(SHARED_AGENT_ID, {}),
        }
    return state


def _load_skills_state() -> dict[str, dict[str, bool]]:
    return _normalize_skills_state(_read_json(SKILLS_STATE_PATH, {}))


def _save_skills_state(state: dict[str, dict[str, bool]]) -> None:
    # 落盘只写规范名；旧 gov-* key 在下次保存时自然淘汰。
    _write_json(SKILLS_STATE_PATH, _normalize_skills_state(state))


def _extract_skill_summary(files: list[dict[str, Any]], skill_id: str) -> tuple[str, str]:
    for f in files:
        for line in str(f.get("content") or "").splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                title = stripped.lstrip("#").strip()
                if title:
                    return title, f"共 {len(files)} 份规范文档"
    return skill_id, f"共 {len(files)} 份规范文档"


def _skills_dir(agent_id: str) -> Path:
    """某智能体（shared 为共用）的技能目录。"""
    return paths.AGENT_CODE_DIR / agent_id / "skills"


def _skill_enabled(state: dict[str, dict[str, bool]], agent_id: str, skill_id: str) -> bool:
    """智能体自己的开关优先；没设过才沿用 shared 的全局开关（旧版迁来的）。"""
    for bucket_id in dict.fromkeys((agent_id, SHARED_AGENT_ID)):
        switches = state.get(bucket_id) or {}
        if skill_id in switches:
            return switches[skill_id]
    return True


def _owners(skill_id: str) -> list[str]:
    """目录里存在该技能的智能体；同名技能可能出现在多个智能体下。"""
    return [
        agent_id
        for agent_id in (SHARED_AGENT_ID, *AGENTS)
        if (_skills_dir(agent_id) / skill_id).is_dir()
    ]


def _require_agent(agent_id: str) -> None:
    if agent_id != SHARED_AGENT_ID and agent_id not in AGENTS:
        raise ConfigError(f"未知的智能体：{agent_id}")


def _unique_owner(skill_id: str, owners: list[str]) -> str:
    """没有显式 agentId 时的唯一归属；同名技能必须显式指定。"""
    if len(owners) > 1:
        raise ConfigError(f"Skill「{skill_id}」在多个智能体下重复，请指定 agentId")
    return owners[0]


def _save_owner(skill_id: str, agent_id: str | None) -> str:
    """保存时的归属：显式 agentId 优先；未指定时按目录唯一归属；新建必须显式指定。"""
    owners = _owners(skill_id)
    if agent_id:
        _require_agent(agent_id)
        if agent_id in owners:
            return agent_id
        if owners:
            raise ConfigError(f"Skill「{skill_id}」已归属 {owners[0]}，不能改归属")
        return agent_id
    if not owners:
        raise ConfigError("新建 Skill 必须指定归属智能体 agentId（默认不共享）")
    return _unique_owner(skill_id, owners)


def _delete_owner(skill_id: str, agent_id: str | None) -> str:
    """删除时的归属：显式 agentId 优先；未指定时按目录唯一归属。"""
    owners = _owners(skill_id)
    if agent_id:
        _require_agent(agent_id)
        if agent_id in owners:
            return agent_id
        if owners:
            raise ConfigError(f"Skill「{skill_id}」不在 {agent_id} 名下")
        return agent_id
    if not owners:
        raise ConfigError(f"Skill 不存在：{skill_id}")
    return _unique_owner(skill_id, owners)


def agent_options() -> list[dict[str, str]]:
    """智能体中心新建 Skill 时可选的归属（默认不共享，需显式选择）。"""
    return [
        {"id": SHARED_AGENT_ID, "name": SHARED_AGENT_NAME},
        *({"id": agent_id, "name": name} for agent_id, name in AGENTS.items()),
    ]


def list_skills() -> list[dict[str, Any]]:
    """列出各智能体名下的 Skill 技能与规范目录（按智能体分组）。"""
    state = _load_skills_state()
    items: list[dict[str, Any]] = []
    for agent_id in (SHARED_AGENT_ID, *AGENTS):
        base = _skills_dir(agent_id)
        if agent_id == SHARED_AGENT_ID:
            base.mkdir(parents=True, exist_ok=True)
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir(), key=lambda p: p.name):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            skill_id = entry.name
            files: list[dict[str, Any]] = []
            for md_file in sorted(entry.rglob("*.md")):
                rel = md_file.relative_to(entry).as_posix()
                content = md_file.read_text(encoding="utf-8")
                files.append(
                    {
                        "filename": rel,
                        "content": content,
                        "charCount": len(content),
                        "updatedAt": _iso_mtime(md_file),
                    }
                )
            title, summary = _extract_skill_summary(files, skill_id)
            items.append(
                {
                    "id": skill_id,
                    "agentId": agent_id,
                    "name": title,
                    "summary": summary,
                    "isSystem": skill_id == "_shared",
                    "isBuiltin": skill_id in _BUILTIN_VISUAL_SKILL_IDS,
                    "enabled": _skill_enabled(state, agent_id, skill_id),
                    "files": files,
                }
            )
    return items


def skill_target(skill_id: str, agent_id: str | None) -> tuple[str, str, Path]:
    """保存、恢复与查历史共用的定位：规范名、归属智能体、技能目录（不创建目录）。"""
    sid = _canonical_skill_id(str(skill_id or "").strip())
    if sid != "_shared" and not _SAFE_SLUG_RE.fullmatch(sid):
        raise ConfigError("Skill 标识仅允许字母、数字、下划线与连字符")
    owner = _save_owner(sid, agent_id)
    if sid == "_shared" and owner not in (SHARED_AGENT_ID, "prototype-agent"):
        raise ConfigError("系统共享规范 _shared 只能放在共用目录或原型生成智能体名下")
    base = _skills_dir(owner)
    return sid, owner, _ensure_contained(base, base / sid)


def save_skill(
    skill_id: str,
    *,
    agent_id: str | None = None,
    filename: str | None = None,
    content: str | None = None,
    enabled: bool | None = None,
) -> dict[str, Any]:
    """创建或更新 Skill 规范文档及启用状态；新技能必须显式指定归属智能体。"""
    sid, owner, skill_dir = skill_target(skill_id, agent_id)
    skill_dir.mkdir(parents=True, exist_ok=True)

    if filename is not None or content is not None:
        fname = str(filename or "SKILL.md").strip()
        if not _SAFE_MD_PATH_RE.fullmatch(fname):
            raise ConfigError(
                "规范文件名必须是 .md 文件，最多带两层子目录（例如 SKILL.md 或 v1/SKILL.md）"
            )
        text = str(content or "")
        if not text.strip():
            raise ConfigError("Skill 规范内容不能为空")
        target = _ensure_contained(skill_dir, skill_dir / fname)
        if sid in _BUILTIN_VISUAL_SKILL_IDS and not target.is_file():
            raise ConfigError("内置视觉技能只能修改已有规范文件，不能新增")
        ai_skill_history.snapshot(owner, sid, skill_dir)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text.rstrip() + "\n", encoding="utf-8")

    if enabled is not None:
        state = _load_skills_state()
        state.setdefault(owner, {})[sid] = bool(enabled)
        _save_skills_state(state)

    for item in list_skills():
        if item["agentId"] == owner and item["id"] == sid:
            return item
    raise ConfigError(f"保存 Skill 失败：{sid}")


def delete_skill(skill_id: str, agent_id: str | None = None) -> dict[str, Any]:
    """删除自定义 Skill 目录（禁止删除系统内置 _shared）。"""
    sid = _canonical_skill_id(str(skill_id or "").strip())
    if sid == "_shared":
        raise ConfigError("系统共享规范 _shared 不可删除")
    if not _SAFE_SLUG_RE.fullmatch(sid):
        raise ConfigError("Skill 标识不合法")
    owner = _delete_owner(sid, agent_id)
    base = _skills_dir(owner)
    skill_dir = _ensure_contained(base, base / sid)
    if not skill_dir.exists():
        raise ConfigError(f"Skill 不存在：{sid}")
    ai_skill_history.snapshot(owner, sid, skill_dir)
    shutil.rmtree(skill_dir)
    state = _load_skills_state()
    bucket = state.get(owner)
    if bucket and sid in bucket:
        bucket.pop(sid, None)
        _save_skills_state(state)
    return {"deleted": sid}


def skill_summary(skill_id: str, agent_id: str | None = None) -> dict[str, Any] | None:
    """技能当前状态的紧凑摘要（不含正文），用于审计留痕；不存在返回 None。"""
    for item in list_skills():
        if item["id"] == skill_id and agent_id in (None, item["agentId"]):
            return {
                "agentId": item["agentId"],
                "enabled": item["enabled"],
                "files": [
                    {"filename": f["filename"], "charCount": f["charCount"]} for f in item["files"]
                ],
            }
    return None
