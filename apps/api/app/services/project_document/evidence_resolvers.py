"""Rule and process evidence resolution helpers."""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.models import (
    BusinessProcess,
    BusinessProcessStep,
    BusinessProcessVersion,
    BusinessRule,
    BusinessRuleVersion,
)
from app.services.customer_scope import _confirmed
from app.services.project_document.constants import STEP_TYPE_LABELS
from app.services.project_document.fields import _format_value, _int_value, _text


def _resolve_rule(
    session: Session | None,
    tenant_id: str,
    ref: dict[str, Any],
    *,
    allow_asset_lookup: bool,
) -> BusinessRule | None:
    if session is None or not allow_asset_lookup:
        return None
    rule_id = _text(ref.get("rule_id") or ref.get("id"))
    if rule_id:
        candidate = session.get(BusinessRule, rule_id)
        if candidate is not None and candidate.tenant_id == tenant_id:
            return candidate
    code = _text(ref.get("code"))
    if code:
        return session.exec(
            select(BusinessRule).where(
                BusinessRule.tenant_id == tenant_id,
                BusinessRule.code == code,
            )
        ).first()
    return None


def _rule_version(
    session: Session, tenant_id: str, rule: BusinessRule
) -> BusinessRuleVersion | None:
    version = (
        session.get(BusinessRuleVersion, rule.current_version_id)
        if rule.current_version_id
        else None
    )
    if version is not None and (version.tenant_id != tenant_id or version.rule_id != rule.id):
        return None
    return version


def _rule_detail(
    session: Session | None, tenant_id: str, ref: dict[str, Any], rule: BusinessRule | None
) -> dict[str, str]:
    if session is not None and rule is not None:
        version = _rule_version(session, tenant_id, rule)
        return {
            "code": rule.code,
            "name": rule.name,
            "rule_type": rule.rule_type,
            "statement": version.statement if version else "",
            "severity": version.severity if version else "",
        }
    return {
        "code": _text(ref.get("code")),
        "name": _text(ref.get("name")),
        "rule_type": _text(ref.get("rule_type")),
        "statement": _text(ref.get("statement")),
        "severity": _text(ref.get("severity")),
    }


def _append_detail(details: list[dict[str, Any]], seen: set[str], detail: dict[str, Any]) -> None:
    if not detail["name"] and not detail["statement"]:
        return
    key = detail["code"] or detail["name"] or detail["statement"]
    if key and key not in seen:
        seen.add(key)
        details.append(detail)


def _rule_details(
    session: Session | None,
    tenant_id: str,
    project_rules: Any,
    *,
    allow_asset_lookup: bool,
) -> list[dict[str, str]]:
    details: list[dict[str, str]] = []
    seen: set[str] = set()
    for ref in project_rules or []:
        if isinstance(ref, str):
            text = ref.strip()
            _append_detail(
                details,
                seen,
                {
                    "code": "",
                    "name": text,
                    "visibility": "direct",
                    "rule_type": "",
                    "statement": "",
                    "severity": "",
                },
            )
            continue
        if not isinstance(ref, dict) or ref.get("kind") == "agent_assembly_confirmation":
            continue
        rule = _resolve_rule(session, tenant_id, ref, allow_asset_lookup=allow_asset_lookup)
        detail = _rule_detail(session, tenant_id, ref, rule)
        detail["visibility"] = "customer" if _confirmed(ref) else "internal"
        _append_detail(details, seen, detail)
    return details


def _resolve_process(
    session: Session | None,
    tenant_id: str,
    ref: Any,
    *,
    allow_asset_lookup: bool,
) -> BusinessProcess | None:
    if session is None or not (allow_asset_lookup and isinstance(ref, dict)):
        return None
    process_id = _text(ref.get("process_id") or ref.get("id"))
    if process_id:
        candidate = session.get(BusinessProcess, process_id)
        if candidate is not None and candidate.tenant_id == tenant_id:
            return candidate
    code = _text(ref.get("code"))
    if code:
        return session.exec(
            select(BusinessProcess).where(
                BusinessProcess.tenant_id == tenant_id,
                BusinessProcess.code == code,
            )
        ).first()
    return None


def _process_version(
    session: Session, tenant_id: str, process: BusinessProcess
) -> BusinessProcessVersion | None:
    version = (
        session.get(BusinessProcessVersion, process.current_version_id)
        if process.current_version_id
        else None
    )
    if version is not None and (version.tenant_id != tenant_id or version.process_id != process.id):
        return None
    return version


def _process_step_rows(
    session: Session, tenant_id: str, version: BusinessProcessVersion
) -> list[dict[str, Any]]:
    step_rows = list(
        session.exec(
            select(BusinessProcessStep)
            .where(
                BusinessProcessStep.process_version_id == version.id,
                BusinessProcessStep.tenant_id == tenant_id,
            )
            .order_by(col(BusinessProcessStep.seq))
        ).all()
    )
    return [
        {
            "seq": int(step.seq or index + 1),
            "key": step.step_key,
            "type": step.step_type,
            "type_label": STEP_TYPE_LABELS.get(step.step_type, step.step_type),
            "role": _text(step.role),
            "terminal": _text(step.terminal),
            "condition": _text(step.condition),
            "inputs": _format_value(step.inputs),
            "outputs": _format_value(step.outputs),
            "optional": bool(step.optional),
            "next_step_key": _text(step.next_step_key),
            "reject_branch": _text(step.reject_branch),
        }
        for index, step in enumerate(step_rows)
    ]


def _process_detail(session: Session, tenant_id: str, process: BusinessProcess) -> dict[str, Any]:
    version = _process_version(session, tenant_id, process)
    steps = _process_step_rows(session, tenant_id, version) if version is not None else []
    return {
        "id": process.id,
        "code": process.code,
        "name": process.name,
        "version": version.semver if version else "",
        "description": _text(process.description or (version.description if version else "")),
        "sla_policy": _text(version.sla_policy if version else ""),
        "step_count": len(steps),
        "steps": steps,
    }


def _process_details(
    session: Session | None,
    tenant_id: str,
    process_refs: Any,
    *,
    allow_asset_lookup: bool,
) -> list[dict[str, Any]]:
    details: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ref in process_refs or []:
        process = _resolve_process(session, tenant_id, ref, allow_asset_lookup=allow_asset_lookup)
        if session is not None and process is not None:
            detail = _process_detail(session, tenant_id, process)
        elif isinstance(ref, dict):
            detail = {
                "id": _text(ref.get("process_id") or ref.get("id")),
                "code": _text(ref.get("code")),
                "name": _text(ref.get("name")),
                "version": _text(ref.get("version") or ref.get("semver")),
                "description": "",
                "sla_policy": "",
                "step_count": _int_value(ref.get("step_count")),
                "steps": [],
            }
        else:
            name = _text(ref)
            detail = {
                "id": "",
                "code": "",
                "name": name,
                "version": "",
                "description": "",
                "sla_policy": "",
                "step_count": 0,
                "steps": [],
            }
        detail["visible"] = not isinstance(ref, dict) or _confirmed(ref)
        key = detail["id"] or detail["code"] or detail["name"]
        if key and key not in seen:
            seen.add(key)
            details.append(detail)
    return details
