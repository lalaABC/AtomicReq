"""需求装配智能体的项目范围口径与查询工具（inspect_project_scope）。

单独成模块控制单文件行数。ai_requirement_service 依赖本模块（方向单一）：
这里只返回已确认范围与已发布规则版本，不返回已撤回规则原文、不返回未确认文本。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_
from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyRun,
    Atom,
    AtomVersion,
    BusinessRule,
    BusinessRuleVersion,
    ProjectRequirement,
    ProjectRuleConfig,
)
from app.services.ai_requirement_chat_candidates import _normalize_name
from app.services.common import is_confirmed_scope, normalize_list
from app.services.rule_service_common import PUBLISHED_RULE_VERSION


def _confirmed_values(
    values: Any, keys: tuple[str, ...], *, published: dict[str, BusinessRuleVersion] | None = None
) -> list[str]:
    result = []
    for entry in values if isinstance(values, list) else [values]:
        if isinstance(entry, dict):
            if not is_confirmed_scope(entry):
                continue
            if published is not None and ("rule_id" in entry or "rule_version_id" in entry):
                version_id = entry.get("rule_version_id")
                version = published.get(version_id) if isinstance(version_id, str) else None
                if version is None or entry.get("rule_id", version.rule_id) != version.rule_id:
                    continue
                entry = version.statement
            else:
                entry = next((entry[key] for key in keys if isinstance(entry.get(key), str)), "")
        if isinstance(entry, str) and entry.strip():
            result.append(entry.strip())
    return result


def _rule_version_ids(values: Any):
    for entry in normalize_list(values):
        if not isinstance(entry, dict) or not is_confirmed_scope(entry):
            continue
        if isinstance(version_id := entry.get("rule_version_id"), str):
            yield version_id
        for key in ("rules", "constraints"):
            if key in entry:
                yield from _rule_version_ids(entry[key])


def _project_requirements(session: Session, actor: Actor, project_id: str) -> list[dict[str, Any]]:
    rows = session.exec(
        select(ProjectRequirement, Atom.module_path, AtomVersion.rules)
        .outerjoin(
            AtomVersion,
            and_(
                col(AtomVersion.id) == ProjectRequirement.atom_version_id,
                col(AtomVersion.tenant_id) == actor.tenant_id,
                col(AtomVersion.status) == "published",
            ),
        )
        .outerjoin(
            Atom,
            and_(col(Atom.id) == AtomVersion.atom_id, col(Atom.tenant_id) == actor.tenant_id),
        )
        .where(
            ProjectRequirement.tenant_id == actor.tenant_id,
            ProjectRequirement.project_id == project_id,
            ProjectRequirement.status == "included",
        )
        .order_by(ProjectRequirement.code)
    ).all()
    version_ids = {
        version_id
        for requirement, _, rule_values in rows
        for values in (requirement.project_rules, rule_values)
        for version_id in _rule_version_ids(values)
    }
    published = {}
    if version_ids:
        versions = session.exec(
            select(BusinessRuleVersion)
            .join(BusinessRule, col(BusinessRule.id) == BusinessRuleVersion.rule_id)
            .where(
                BusinessRule.tenant_id == actor.tenant_id,
                BusinessRuleVersion.tenant_id == actor.tenant_id,
                col(BusinessRuleVersion.id).in_(version_ids),
                BusinessRuleVersion.status == PUBLISHED_RULE_VERSION,
            )
        ).all()
        published = {version.id: version for version in versions}
    included = []
    for requirement, module_path, rule_values in rows:
        fields, permissions = [], []
        rules = _confirmed_values(rule_values, ("description", "name"), published=published)
        for entry in requirement.project_rules or []:
            if isinstance(entry, dict) and entry.get("kind") in (
                "agent_assembly_confirmation",
                "prototype_fields",
            ):
                if not is_confirmed_scope(entry):
                    continue
                fields.extend(_confirmed_values(entry.get("fields"), ("label", "name")))
                permissions.extend(_confirmed_values(entry.get("permissions"), ("name",)))
                for key in ("rules", "constraints"):
                    rules.extend(
                        _confirmed_values(
                            entry.get(key),
                            ("description", "statement", "name"),
                            published=published,
                        )
                    )
            else:
                rules.extend(
                    _confirmed_values(
                        entry, ("statement", "description", "name"), published=published
                    )
                )
        included.append(
            {
                "code": requirement.code,
                "name": requirement.name,
                "origin": requirement.origin,
                "module_path": module_path or requirement.custom_module_path,
                "layer": requirement.layer,
                "page_name": requirement.page_name,
                "backend_dependencies": requirement.backend_dependencies or [],
                "status": requirement.status,
                "fields": list(dict.fromkeys(fields)),
                "rules": list(dict.fromkeys(rules)),
                "permissions": list(dict.fromkeys(permissions)),
            }
        )
    return included


def _project_rules(session: Session, actor: Actor, project_id: str) -> list[dict]:
    rows = session.exec(
        select(BusinessRule.name, BusinessRuleVersion.statement, ProjectRuleConfig.params)
        .select_from(ProjectRuleConfig)
        .join(BusinessRule, col(BusinessRule.id) == ProjectRuleConfig.rule_id)
        .join(BusinessRuleVersion, col(BusinessRuleVersion.id) == ProjectRuleConfig.rule_version_id)
        .where(
            ProjectRuleConfig.tenant_id == actor.tenant_id,
            ProjectRuleConfig.project_id == project_id,
            col(ProjectRuleConfig.enabled).is_(True),
            BusinessRule.tenant_id == actor.tenant_id,
            BusinessRuleVersion.tenant_id == actor.tenant_id,
            BusinessRuleVersion.rule_id == BusinessRule.id,
            BusinessRuleVersion.status == PUBLISHED_RULE_VERSION,
        )
        .order_by(BusinessRule.code)
    )
    return [
        {"name": name, "statement": statement, "params": _confirmed_params(params)}
        for name, statement, params in rows
    ]


_PENDING_STATUSES = ("pending_review", "review_required")


def _scope_keys(session: Session, actor: Actor, project_id: str) -> tuple[set[str], set[str]]:
    """项目当前范围的去重键：已纳入需求 + 全部轮次未采纳候选。

    模型每轮都可能重新给出完整方案；这里把两处已有的功能都算作"已在范围内"，
    服务端据此只落真正新增的候选，避免清单反复重画与重复条目。
    """
    codes: set[str] = set()
    names: set[str] = set()
    requirement_rows = session.exec(
        select(ProjectRequirement.name, Atom.code)
        .outerjoin(
            AtomVersion,
            (col(AtomVersion.id) == ProjectRequirement.atom_version_id)
            & (col(AtomVersion.tenant_id) == actor.tenant_id),
        )
        .outerjoin(
            Atom,
            (col(Atom.id) == AtomVersion.atom_id) & (col(Atom.tenant_id) == actor.tenant_id),
        )
        .where(
            ProjectRequirement.tenant_id == actor.tenant_id,
            ProjectRequirement.project_id == project_id,
            ProjectRequirement.status == "included",
        )
    ).all()
    for name, atom_code in requirement_rows:
        normalized = _normalize_name(name)
        if normalized:
            names.add(normalized)
        if atom_code:
            codes.add(str(atom_code).strip().upper())
    pending_rows = session.exec(
        select(
            AgentAssemblyCandidate.proposed_config,
            AgentAssemblyCandidate.object_label,
            Atom.code,
        )
        .join(AgentAssemblyRun, col(AgentAssemblyRun.id) == AgentAssemblyCandidate.run_id)
        .outerjoin(
            Atom,
            (col(Atom.id) == AgentAssemblyCandidate.atom_id) & (Atom.tenant_id == actor.tenant_id),
        )
        .where(
            AgentAssemblyRun.tenant_id == actor.tenant_id,
            AgentAssemblyRun.project_id == project_id,
            col(AgentAssemblyCandidate.status).in_(_PENDING_STATUSES),
        )
    ).all()
    for cfg, object_label, atom_code in pending_rows:
        config = cfg if isinstance(cfg, dict) else {}
        normalized = _normalize_name(config.get("name") or object_label)
        if normalized:
            names.add(normalized)
        if atom_code:
            codes.add(str(atom_code).strip().upper())
    return codes, names


def _pending_candidates(session: Session, actor: Actor, project_id: str) -> list[dict[str, Any]]:
    """尚未采纳的候选也要回喂模型，否则它会认为项目还是空的而整套重提。"""
    rows = session.exec(
        select(
            AgentAssemblyCandidate.proposed_config,
            AgentAssemblyCandidate.object_label,
            AgentAssemblyCandidate.status,
        )
        .join(AgentAssemblyRun, col(AgentAssemblyRun.id) == AgentAssemblyCandidate.run_id)
        .where(
            AgentAssemblyRun.tenant_id == actor.tenant_id,
            AgentAssemblyRun.project_id == project_id,
            col(AgentAssemblyCandidate.status).in_(_PENDING_STATUSES),
        )
        .order_by(col(AgentAssemblyCandidate.created_at), AgentAssemblyCandidate.id)
    ).all()
    result: list[dict[str, Any]] = []
    for cfg, object_label, status_value in rows:
        config = cfg if isinstance(cfg, dict) else {}
        name = str(config.get("name") or object_label or "").strip()
        if not name:
            continue
        result.append(
            {
                "name": name,
                "module_path": str(config.get("module_path") or "").strip(),
                "origin": str(config.get("origin") or "").strip(),
                "change_type": str(config.get("change_type") or "add"),
                "status": status_value,
            }
        )
    return result


def _confirmed_params(value: Any) -> Any:
    if isinstance(value, dict):
        if not is_confirmed_scope(value):
            return {}
        return {
            key: _confirmed_params(child)
            for key, child in value.items()
            if not isinstance(child, dict) or is_confirmed_scope(child)
        }
    if isinstance(value, list):
        return [
            _confirmed_params(child)
            for child in value
            if not isinstance(child, dict) or is_confirmed_scope(child)
        ]
    return value


def _short(text: Any, limit: int) -> str:
    return str(text or "").strip()[:limit]


def _keyword_match(query: str, *values: Any) -> bool:
    if not query:
        return True
    return any(query.casefold() in str(value or "").casefold() for value in values)


def inspect_project_scope(
    session: Session,
    actor: Actor,
    project_id: str,
    *,
    query: Any = None,
    module_filter: Any = None,
    include_pending: Any = True,
) -> dict[str, Any]:
    """查询当前项目已纳入需求、未采纳候选与已启用规则（不含已撤回规则原文）。"""

    keyword = str(query or "").strip()
    module_text = str(module_filter or "").strip()
    with_pending = include_pending is not False
    requirements = [
        {
            "code": row["code"],
            "name": row["name"],
            "module_path": row["module_path"],
            "origin": row["origin"],
            "layer": row["layer"],
            "page_name": row["page_name"],
            "fields": row["fields"],
            "rules": row["rules"],
            "permissions": row["permissions"],
            "backend_dependencies": row["backend_dependencies"],
        }
        for row in _project_requirements(session, actor, project_id)
        if _keyword_match(keyword, row["code"], row["name"], row["module_path"])
        and _keyword_match(module_text, row["module_path"])
    ]
    pending = []
    if with_pending:
        pending = [
            row
            for row in _pending_candidates(session, actor, project_id)
            if _keyword_match(keyword, row["name"], row["module_path"])
            and _keyword_match(module_text, row["module_path"])
        ]
    module_counts: dict[str, int] = {}
    for row in requirements:
        key = str(row["module_path"] or "未归类").split("/")[0].strip() or "未归类"
        module_counts[key] = module_counts.get(key, 0) + 1
    return {
        "requirements_total": len(requirements),
        "requirements": requirements,
        "module_counts": module_counts,
        "pending_candidates": pending,
        "project_rules": [
            {"name": row.get("name"), "statement": _short(row.get("statement"), 200)}
            for row in _project_rules(session, actor, project_id)
        ],
    }
