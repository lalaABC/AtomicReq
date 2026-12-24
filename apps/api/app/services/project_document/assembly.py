"""将当前项目或锁版来源归一为事实，预览和下载不生成正文。"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import AtomVersion
from app.services import project_service
from app.services.common import (
    estimate_total,
    hours_to_days,
    normalize_estimate,
    round_hours,
)
from app.services.customer_scope import confirmed_terms, private_values
from app.services.project_document.constants import ExportAudience
from app.services.project_document.evidence import _process_details, _rule_details
from app.services.project_document.fields import (
    _acceptance_line,
    _collect_texts,
    _confirmation_rules,
    _content_io,
    _item_gaps,
    _module_levels,
    _normalize_acceptance,
    _origin_label,
    _split_terms,
    _text,
    _unique,
)
from app.services.project_review_lifecycle import confirmation_questions, confirmation_state
from app.services.testcase_service import version_acceptance_by_id


def _build_item(
    session: Session | None,
    tenant_id: str,
    row: dict[str, Any],
    version: dict[str, Any],
    *,
    allow_asset_lookup: bool,
) -> dict[str, Any]:
    level1, level2 = _module_levels(row.get("custom_module_path") or row.get("module_path"))
    raw_scope = version.get("scope")
    scope: dict[str, Any] = raw_scope if isinstance(raw_scope, dict) else {}
    description = _text(row.get("description"))
    statement = _text(version.get("statement"))
    roles = _split_terms(row.get("role")) or _split_terms(scope.get("roles"))
    terminals = _split_terms(row.get("terminal")) or _split_terms(scope.get("terminals"))
    confirmation = _confirmation_rules(row.get("project_rules"))
    version_rules = _collect_texts(version.get("rules"))
    rules = _rule_details(
        session,
        tenant_id,
        row.get("project_rules"),
        allow_asset_lookup=allow_asset_lookup,
    )
    processes = _process_details(
        session,
        tenant_id,
        row.get("process_refs"),
        allow_asset_lookup=allow_asset_lookup,
    )
    exclusions = _unique(
        _collect_texts(row.get("exclusions")) + _collect_texts(version.get("exclusions"))
    )
    acceptance_raw = row.get("acceptance_overrides") or version.get("acceptance") or []
    acceptance = _normalize_acceptance(acceptance_raw)
    constraints = _unique(confirmation["constraints"] + confirmation["rules"] + version_rules)
    # 先按确认记录的版本和可见范围选定对客条款，再转换成纯文本。
    private = private_values(row)
    business_fields, business_rules = confirmed_terms({**row, "atom_version": version}, private)
    io = _content_io(version)
    has_rule_refs = any(
        isinstance(ref, dict)
        and ref.get("kind") != "agent_assembly_confirmation"
        and (ref.get("rule_id") or ref.get("id") or ref.get("code") or ref.get("name"))
        for ref in (row.get("project_rules") or [])
    )
    has_process_refs = bool(row.get("process_refs"))
    estimate = normalize_estimate(row.get("estimate") or {})
    hours = round_hours(estimate_total(estimate))
    days = hours_to_days(hours)
    item: dict[str, Any] = {
        "id": str(row.get("id") or ""),
        "code": str(row.get("code") or ""),
        "name": str(row.get("name") or ""),
        "level1": level1,
        "level2": level2,
        "module_path": str(row.get("custom_module_path") or row.get("module_path") or ""),
        "status": str(row.get("status") or "included"),
        "priority": str(row.get("priority") or ""),
        "origin": str(row.get("origin") or "reuse"),
        "is_standard": bool(
            version
            and row.get("origin", "reuse") == "reuse"
            and not any(
                row.get(k)
                for k in (
                    "variant_config",
                    "acceptance_overrides",
                    "project_rules",
                    "process_refs",
                    "exclusions",
                )
            )
            and (not description or description == statement)
        ),
        "layer": _text(row.get("layer")),
        "variant_config": row.get("variant_config") or {},
        "page_name": _text(row.get("page_name")),
        "dependencies": _collect_texts(row.get("backend_dependencies")),
        "origin_label": _origin_label(str(row.get("origin") or "reuse")),
        "atom_code": str(row.get("atom_code") or ""),
        "semver": str(row.get("semver") or ""),
        "description": description,
        "statement": statement,
        "roles": roles,
        "terminals": terminals,
        "fields": confirmation["fields"],
        "business_fields": business_fields,
        "business_rules": business_rules,
        "private_values": private,
        "customer_name": _text(row.get("customer_name")),
        "permissions": confirmation["permissions"],
        "rules": rules,
        "constraints": constraints,
        "processes": processes,
        "exclusions": exclusions,
        "acceptance": acceptance,
        "io": io,
        "has_rule_refs": has_rule_refs,
        "has_process_refs": has_process_refs,
        "estimate": estimate,
        "hours": hours,
        "days": days,
    }
    item["gaps"] = _item_gaps(item)
    item["acceptance_text"] = "；".join(
        _acceptance_line(entry, audience="internal") for entry in acceptance
    )
    return item


def _version_payload(
    row: dict[str, Any],
    versions_by_id: dict[str, AtomVersion],
    criteria_by_id: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    # 待评审行仍可能只有版本引用。显式快照即使为空，也不借用其他行的标准版本。
    if "atom_version" in row:
        snapshot_version = row["atom_version"]
        return snapshot_version if isinstance(snapshot_version, dict) else {}
    version_id = str(row.get("atom_version_id") or "")
    version = versions_by_id.get(version_id)
    if version is None:
        return {}
    return {
        "id": version.id,
        "semver": version.semver,
        "statement": version.statement,
        "scope": version.scope,
        "content": version.content,
        "rules": version.rules,
        "exclusions": version.exclusions,
        "acceptance": criteria_by_id[version_id],
    }


def build_export_context(
    session: Session,
    actor: Actor,
    project_id: str,
    audience: ExportAudience = "customer",
) -> dict[str, Any]:
    """Build the shared projection consumed by preview and every export format."""
    detail = project_service.get_project(session, project_id, actor)
    rows = list(detail.get("requirements") or [])
    allow_asset_lookup = not bool(detail.get("revision_locked"))

    version_ids = {
        str(row["atom_version_id"])
        for row in rows
        if row.get("atom_version_id") and "atom_version" not in row
    }
    versions_by_id: dict[str, AtomVersion] = (
        {
            version.id: version
            for version in session.exec(
                select(AtomVersion).where(
                    col(AtomVersion.id).in_(version_ids),
                    col(AtomVersion.tenant_id) == actor.tenant_id,
                )
            ).all()
        }
        if version_ids
        else {}
    )

    criteria_by_id = version_acceptance_by_id(session, versions_by_id)
    items = [
        _build_item(
            session,
            actor.tenant_id,
            row,
            _version_payload(row, versions_by_id, criteria_by_id),
            allow_asset_lookup=allow_asset_lookup,
        )
        for row in rows
    ]
    questions = []
    if audience == "internal":
        if detail.get("revision_locked"):
            state = confirmation_state(session, actor, project_id)
            questions = state["questions"]
            detail = {**detail, "confirmation_evidence": state.get("confirmation_evidence")}
        else:
            questions = confirmation_questions(session, actor, project_id)
    return build_context_from_items(detail, items, audience, questions)


def build_context_from_items(
    detail: dict[str, Any],
    items: list[dict[str, Any]],
    audience: ExportAudience,
    questions: list[dict[str, Any]],
) -> dict[str, Any]:
    """工作台与指定归档均从各自选定的项目版本构造文档，不回读其他版本。"""
    included = [item for item in items if item["status"] == "included"]
    excluded = [item for item in items if item["status"] != "included"]

    hierarchy: OrderedDict[str, OrderedDict[str, list[dict[str, Any]]]] = OrderedDict()
    for item in included:
        hierarchy.setdefault(item["level1"], OrderedDict()).setdefault(item["level2"], []).append(
            item
        )

    totals = normalize_estimate(detail.get("totals") or {})
    total_hours = round_hours(float(detail.get("total_hours") or 0.0))
    total_days = hours_to_days(total_hours)

    endpoint_union = _unique(
        list(detail.get("endpoints") or [])
        + [terminal for item in included for terminal in item["terminals"]]
    )
    project = {
        "id": detail["id"],
        "code": detail["code"],
        "name": detail["name"],
        "customer_name": detail.get("customer_name"),
        "industry": detail.get("industry"),
        "region": detail.get("region"),
        "stage": detail.get("stage"),
        "owner_name": detail.get("owner_name"),
        "endpoints": list(detail.get("endpoints") or []),
        "revision": int(detail.get("revision") or 0),
        "revision_locked": bool(detail.get("revision_locked")),
        "approved_hash": detail.get("approved_hash"),
        "hours_unverified": bool(detail.get("approved_hours_diagnostic")),
        "requirement_count": len(items),
        "baseline_version": _text(detail.get("baseline_version")),
        "generated_at": _text(detail.get("generated_at")),
        "tech_stack": _unique(detail.get("tech_stack")) if audience == "internal" else [],
        "included_count": len(included),
        "excluded_count": len(excluded),
        "total_hours": total_hours,
        "total_days": total_days,
        "totals": totals if audience == "internal" else {},
    }
    audience_label = "客户交付版" if audience == "customer" else "内部评审版"
    if detail.get("approved_hash"):
        status_label = "已批准锁版快照"
    elif project["baseline_version"] and not project["baseline_version"].startswith("R"):
        status_label = "历史快照"
    elif detail.get("revision_locked"):
        status_label = "已锁版待评审"
    else:
        status_label = "草稿"

    ctx: dict[str, Any] = {
        "project": project,
        "audience": audience,
        "audience_label": audience_label,
        "status_label": status_label,
        "included": included,
        "excluded": excluded,
        "items": items,
        "hierarchy": hierarchy,
        "totals": totals,
        "total_hours": total_hours,
        "total_days": total_days,
        "endpoint_union": endpoint_union,
        "questions": questions if audience == "internal" else [],
        "confirmation_evidence": detail.get("confirmation_evidence"),
    }

    return ctx
