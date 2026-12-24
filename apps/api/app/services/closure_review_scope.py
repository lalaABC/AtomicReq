"""项目方案闭环审核：服务端业务快照构建。

快照用于两件事：
1. 对完整有效业务字段计算稳定 hash（不截断，避免改尾部后被误判 current）；
2. 作为 Node 审核输入。是否超出 Node 单次审核范围由 `closure_review_model`
   显式判定，绝不在这里静默截尾。
"""

from __future__ import annotations

import json
import re
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import (
    Atom,
    AtomVersion,
    BusinessRule,
    BusinessRuleVersion,
    ProjectRuleConfig,
)
from app.services import (
    closure_review_process_scope as _process_scope,
)
from app.services import project_memory_catalog, project_service
from app.services.project_document.evidence import _rule_details
from app.services.project_review_lifecycle import confirmation_questions


def _text(value: Any) -> Any:
    """保留完整文本，只去掉首尾空白；空串归一为 None。"""
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    return value


def _value(value: Any) -> Any:
    """完整 JSON 化，不按深度/长度截断；字典键排序保证 hash 稳定。"""
    if isinstance(value, dict):
        return {
            str(key): _value(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_value(item) for item in value]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _list(values: Any) -> list[Any]:
    if not isinstance(values, list):
        return []
    result: list[Any] = []
    for value in values:
        cleaned = _value(value)
        if cleaned is None:
            continue
        result.append(cleaned)
    return result


def _dedupe(values: list[Any]) -> list[Any]:
    result: list[Any] = []
    seen: set[str] = set()
    for value in values:
        key = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def _merge_lists(*groups: Any) -> list[Any]:
    merged: list[Any] = []
    for group in groups:
        if isinstance(group, list):
            merged.extend(_list(group))
        elif group is not None:
            cleaned = _value(group)
            if cleaned is not None:
                merged.append(cleaned)
    return _dedupe(merged)


def _text_values(raw: Any) -> list[str]:
    values = raw if isinstance(raw, list) else [raw] if raw is not None else []
    result: list[str] = []
    for value in values:
        if isinstance(value, str) and value.strip():
            result.append(value.strip())
        elif isinstance(value, dict):
            for key in ("name", "label", "role", "terminal"):
                text = value.get(key)
                if isinstance(text, str) and text.strip():
                    result.append(text.strip())
                    break
    return list(dict.fromkeys(result))


_TERM_SPLIT_RE = re.compile(r"[,，、/|;；]+")


def _term_values(raw: Any) -> list[str]:
    """角色/业务端按项目清单口径拆分；项目值优先于 pinned 标准 scope。"""
    values = raw if isinstance(raw, list) else [raw] if raw is not None else []
    result: list[str] = []
    for value in values:
        if isinstance(value, str):
            result.extend(part.strip() for part in _TERM_SPLIT_RE.split(value) if part.strip())
        elif isinstance(value, dict):
            for key in ("name", "label", "role", "terminal"):
                text = value.get(key)
                if isinstance(text, str) and text.strip():
                    result.extend(
                        part.strip() for part in _TERM_SPLIT_RE.split(text) if part.strip()
                    )
                    break
    return list(dict.fromkeys(result))


def _atom_context(
    session: Session, tenant_id: str, row: dict[str, Any]
) -> tuple[AtomVersion | None, Atom | None, dict[str, Any], dict[str, Any]]:
    version: AtomVersion | None = None
    atom: Atom | None = None
    version_id = row.get("atom_version_id")
    if isinstance(version_id, str) and version_id:
        version = session.get(AtomVersion, version_id)
        if version is not None and version.tenant_id != tenant_id:
            version = None
        if version is not None:
            atom = session.get(Atom, version.atom_id)
            if atom is not None and atom.tenant_id != tenant_id:
                atom = None
    snapshot_version = row.get("atom_version")
    snapshot_atom = row.get("atom")
    return (
        version,
        atom,
        snapshot_version if isinstance(snapshot_version, dict) else {},
        snapshot_atom if isinstance(snapshot_atom, dict) else {},
    )


def _requirement_scope(
    session: Session,
    tenant_id: str,
    row: dict[str, Any],
    *,
    allow_asset_lookup: bool,
) -> dict[str, Any]:
    version, atom, snap_version, snap_atom = _atom_context(session, tenant_id, row)
    raw_scope = version.scope if version is not None else snap_version.get("scope")
    atom_scope = raw_scope if isinstance(raw_scope, dict) else {}
    statement = version.statement if version is not None else snap_version.get("statement")
    base_rules = version.rules if version is not None else snap_version.get("rules")
    base_exclusions = version.exclusions if version is not None else snap_version.get("exclusions")
    base_acceptance = version.acceptance if version is not None else snap_version.get("acceptance")

    project_roles = _term_values(row.get("role"))
    standard_roles = _term_values(atom_scope.get("roles"))
    resolved_rules = _rule_details(
        session,
        tenant_id,
        row.get("project_rules"),
        allow_asset_lookup=allow_asset_lookup,
    )
    roles = project_roles or standard_roles
    roles_source = "project" if project_roles else ("standard" if standard_roles else None)

    project_terminals = _term_values(row.get("terminal"))
    standard_terminals = _term_values(atom_scope.get("terminals"))
    terminals = project_terminals or standard_terminals
    terminals_source = (
        "project" if project_terminals else ("standard" if standard_terminals else None)
    )
    module = (
        row.get("module_path")
        or row.get("custom_module_path")
        or (atom.module_path if atom is not None else None)
        or snap_atom.get("module_path")
    )
    acceptance = row.get("acceptance_overrides") or base_acceptance

    atom_id = row.get("atom_id") or (atom.id if atom is not None else snap_atom.get("id"))
    atom_code = row.get("atom_code") or (atom.code if atom is not None else snap_atom.get("code"))
    atom_name = row.get("atom_name") or (atom.name if atom is not None else snap_atom.get("name"))
    standard_scope = {
        key: value
        for key, value in atom_scope.items()
        if key not in {"roles", "terminals", "role", "terminal"}
    }
    atom_payload = None
    if atom_id or atom_code or atom_name:
        atom_payload = {
            "id": atom_id,
            "code": atom_code,
            "name": atom_name,
            "module_path": (atom.module_path if atom is not None else None)
            or snap_atom.get("module_path"),
            "semver": (version.semver if version is not None else snap_version.get("semver")),
        }

    return {
        "id": row.get("id"),
        "code": _text(row.get("code")),
        "name": _text(row.get("name")),
        "origin": _text(row.get("origin")),
        "status": _text(row.get("status")),
        "layer": _text(row.get("layer")),
        "page_name": _text(row.get("page_name")),
        "backend_dependencies": _list(row.get("backend_dependencies")),
        "module": _text(module),
        "priority": _text(row.get("priority")),
        "role": _text(row.get("role")),
        "roles": roles,
        "roles_source": roles_source,
        "roles_note": "roles 为实际生效角色；standard_roles 仅为标准版本原值",
        "standard_roles": standard_roles,
        "terminal": _text(row.get("terminal")),
        "terminals": terminals,
        "terminals_source": terminals_source,
        "terminals_note": "terminals 为实际生效业务端；standard_terminals 仅为标准版本原值",
        "standard_terminals": standard_terminals,
        "description": _text(row.get("description")) or _text(statement),
        "statement": _text(statement),
        "business_rules": _merge_lists(base_rules, resolved_rules, row.get("project_rules")),
        "project_rule_refs": _list(row.get("project_rules")),
        "exclusions": _merge_lists(base_exclusions, row.get("exclusions")),
        "acceptance": _list(acceptance),
        "process_refs": _list(row.get("process_refs")),
        "variant_config": _value(row.get("variant_config") or {}),
        "derived_variant_id": row.get("derived_variant_id"),
        "standard_scope": _value(standard_scope),
        "atom": atom_payload,
    }


def _project_rule_payloads(
    session: Session, tenant_id: str, project_id: str
) -> list[dict[str, Any]]:
    rows = session.exec(
        select(ProjectRuleConfig, BusinessRule)
        .join(BusinessRule, col(BusinessRule.id) == col(ProjectRuleConfig.rule_id))
        .where(
            ProjectRuleConfig.tenant_id == tenant_id,
            ProjectRuleConfig.project_id == project_id,
            col(ProjectRuleConfig.enabled).is_(True),
            BusinessRule.tenant_id == tenant_id,
        )
        .order_by(BusinessRule.code)
    ).all()
    result: list[dict[str, Any]] = []
    for config, rule in rows:
        version = (
            session.get(BusinessRuleVersion, config.rule_version_id)
            if config.rule_version_id
            else None
        )
        if version is not None and (version.tenant_id != tenant_id or version.rule_id != rule.id):
            version = None
        if version is None and rule.current_version_id:
            version = session.get(BusinessRuleVersion, rule.current_version_id)
            if version is not None and (
                version.tenant_id != tenant_id or version.rule_id != rule.id
            ):
                version = None
        result.append(
            {
                "id": config.id,
                "rule_id": rule.id,
                "code": rule.code,
                "name": rule.name,
                "rule_type": rule.rule_type,
                "version": version.semver if version is not None else None,
                "statement": _text(version.statement if version is not None else None),
                "severity": version.severity if version is not None else None,
                "parameter_schema": _value(version.parameter_schema if version is not None else {}),
                "default_params": _value(version.default_params if version is not None else {}),
                "params": _value(config.params or {}),
                "note": _text(config.note),
            }
        )
    return result


def _confirmation_questions(
    session: Session, actor: Actor, project_id: str
) -> list[dict[str, Any]]:
    rows = confirmation_questions(session, actor, project_id)
    result: list[dict[str, Any]] = []
    for row in rows:
        question = _text(row.get("question"))
        if not question:
            continue
        answer = _text(row.get("answer"))
        required = bool(row.get("required", True))
        result.append(
            {
                "question": question,
                "required": required,
                "status": "confirmed" if answer else "open",
                "answer": answer,
            }
        )
    return result


def build_scope(session: Session, actor: Actor, project_id: str) -> dict[str, Any]:
    """构造服务端权威业务快照；顺序与时间戳均不参与 hash，也不截断业务字段。"""
    detail = project_service.get_project(session, project_id, actor)
    requirements = [
        row
        for row in detail.get("requirements") or []
        if isinstance(row, dict) and row.get("status") == "included"
    ]
    requirements.sort(key=lambda row: (str(row.get("code") or ""), str(row.get("id") or "")))
    allow_asset_lookup = not bool(detail.get("revision_locked"))
    return {
        "schema": "atomicreq.closure_review.v1",
        "project": {
            "id": detail.get("id"),
            "code": detail.get("code"),
            "name": detail.get("name"),
            "industry": detail.get("industry"),
            "region": detail.get("region"),
            "endpoints": _text_values(detail.get("endpoints")),
            "tech_stack": _text_values(detail.get("tech_stack")),
            "initial_brief": _text(detail.get("initial_brief")),
        },
        "requirements": [
            _requirement_scope(
                session,
                actor.tenant_id,
                row,
                allow_asset_lookup=allow_asset_lookup,
            )
            for row in requirements
        ],
        "business_rules": _project_rule_payloads(session, actor.tenant_id, project_id),
        "business_processes": _process_scope.project_process_payloads(
            session,
            actor.tenant_id,
            project_id,
            requirements,
            allow_asset_lookup=allow_asset_lookup,
        ),
        "confirmation_questions": _confirmation_questions(session, actor, project_id),
        # 分层记忆包：L0 红线全文 + L1 全量目录 + L2 与本次需求相关的决策/偏好全文。
        # 参与 canonical_hash：任何记忆新增/修改/撤回/豁免都会让旧质检标 stale。
        "project_memory": _project_memory_scope(session, actor.tenant_id, project_id, requirements),
    }


def _project_memory_scope(
    session: Any, tenant_id: str, project_id: str, requirements: list[dict[str, Any]]
) -> dict[str, Any]:
    """构造快照里的 project_memory 分层包（严禁对记忆内容做固定字数截断）。"""
    catalog = project_memory_catalog.build_memory_catalog(session, tenant_id, project_id)
    keywords: list[str] = []
    for row in requirements:
        for value in (row.get("name"), row.get("module"), row.get("description")):
            text_value = str(value or "").strip()
            if text_value:
                keywords.append(text_value)
    l2_matched = project_memory_catalog.select_relevant_memories(
        session, tenant_id, project_id, keywords=keywords, limit=30
    )
    catalog["l2_matched"] = l2_matched
    return catalog
