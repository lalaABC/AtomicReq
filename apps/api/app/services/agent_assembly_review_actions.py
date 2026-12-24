from __future__ import annotations

import re
from typing import Any

from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.errors import not_found
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyRun,
    Atom,
    AtomVersion,
    CapabilityTemplate,
    ProjectRequirement,
)
from app.schemas.atom import ProjectRequirementUpdate
from app.schemas.capability import AssemblyReviewRequest
from app.services import agent_assembly_review, project_memory_pipeline, project_service
from app.services.agent_assembly_intent import _missing_slots
from app.services.agent_assembly_review import candidate_dict
from app.services.common import estimate_total, normalize_estimate
from app.services.project.greenfield import require_estimate_edit


def _apply_slot_values(
    session: Session,
    candidate: AgentAssemblyCandidate,
    run: AgentAssemblyRun,
    slot_values: dict[str, str],
) -> None:
    template = session.get(CapabilityTemplate, candidate.template_id)
    intent = dict(run.intent or {})
    config = dict(candidate.proposed_config or {})
    for slot, raw in slot_values.items():
        agent_assembly_review.apply_slot_value(intent, config, slot, raw)
    candidate.proposed_config = config
    run.intent = intent
    if template is not None:
        missing = _missing_slots(template, intent, config, candidate.rule_refs or [])
    else:
        missing = list(candidate.missing_slots or [])
    if not candidate.atom_version_id and "atom_instance" not in missing:
        missing.append("atom_instance")
    candidate.missing_slots = list(dict.fromkeys(missing))
    session.add(candidate)
    session.add(run)


def _refresh_run_status(session: Session, run: AgentAssemblyRun) -> None:
    statuses = session.exec(
        select(AgentAssemblyCandidate.status).where(
            AgentAssemblyCandidate.run_id == run.id,
            AgentAssemblyCandidate.tenant_id == run.tenant_id,
        )
    ).all()
    if not statuses:
        return
    terminal = {"approved", "rejected", "superseded"}
    if all(status in terminal for status in statuses):
        run.status = "approved" if "approved" in statuses else "rejected"
    elif "review_required" in statuses:
        run.status = "review_required"
    else:
        run.status = "pending_review"
    session.add(run)


_NAME_NOISE_RE = re.compile(r"[\s\W_]+", re.UNICODE)


def _normalize_requirement_name(value: Any) -> str:
    return _NAME_NOISE_RE.sub("", str(value or "")).lower()


def _requirement_summary(requirement: ProjectRequirement) -> dict[str, Any]:
    return {
        "id": requirement.id,
        "code": requirement.code,
        "name": requirement.name,
        "origin": requirement.origin,
        "atom_version_id": requirement.atom_version_id,
        "custom_module_path": requirement.custom_module_path,
        "estimate": requirement.estimate,
        "project_id": requirement.project_id,
        "status": requirement.status,
        "source": requirement.source,
    }


def _find_duplicate_requirement(
    session: Session,
    actor: Actor,
    project_id: str,
    candidate: AgentAssemblyCandidate,
    cfg: dict[str, Any],
    name_override: str | None,
) -> ProjectRequirement | None:
    """采纳前查重：同标准功能编码或同名需求已纳入时不再新建。

    前端只有精确同名/同编码去重，且只在批量采纳弹窗生效；单条采纳必须由服务端
    兜住，否则 AI 换个说法重提的功能会重复入单。
    """
    atom_code = ""
    if candidate.atom_id:
        atom = session.get(Atom, candidate.atom_id)
        atom_code = (atom.code if atom else "") or ""
    wanted_name = _normalize_requirement_name(
        name_override or cfg.get("name") or candidate.object_label
    )
    rows = session.exec(
        select(ProjectRequirement).where(
            ProjectRequirement.tenant_id == actor.tenant_id,
            ProjectRequirement.project_id == project_id,
            ProjectRequirement.status == "included",
        )
    ).all()
    for row in rows:
        if atom_code and row.atom_version_id:
            version = session.get(AtomVersion, row.atom_version_id)
            row_atom = session.get(Atom, version.atom_id) if version else None
            if row_atom is not None and row_atom.code == atom_code:
                return row
        if wanted_name and _normalize_requirement_name(row.name) == wanted_name:
            return row
    return None


def _record_review(
    session: Session,
    actor: Actor,
    candidate: AgentAssemblyCandidate,
    payload: AssemblyReviewRequest,
    before: dict[str, Any],
    decision: str,
    note: str | None,
) -> None:
    # 通过 service 模块取模型，保持 monkeypatch/hotfix 对两条审计写入路径一致生效。
    from app.services import agent_assembly_service

    session.add(candidate)
    session.add(
        agent_assembly_service.AgentAssemblyReview(
            tenant_id=actor.tenant_id,
            candidate_id=candidate.id,
            reviewer_id=actor.user_id,
            decision=decision,
            note=note,
            before=before,
            after=candidate_dict(candidate),
        )
    )


def _supersede_duplicate(
    session: Session,
    actor: Actor,
    run: AgentAssemblyRun,
    candidate: AgentAssemblyCandidate,
    payload: AssemblyReviewRequest,
    before: dict[str, Any],
    duplicate: ProjectRequirement,
) -> dict[str, Any]:
    candidate.status = "superseded"
    candidate.review_note = payload.note or "与已纳入需求重复，自动跳过"
    _record_review(session, actor, candidate, payload, before, "approve", candidate.review_note)
    _refresh_run_status(session, run)
    session.commit()
    return {
        "candidate": candidate_dict(candidate),
        "requirement": _requirement_summary(duplicate),
        "deduped": True,
    }


def _review_change_candidate(
    session: Session,
    actor: Actor,
    run: AgentAssemblyRun,
    candidate: AgentAssemblyCandidate,
    payload: AssemblyReviewRequest,
    before: dict[str, Any],
    change_type: str,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """采纳 AI 对已有需求的修改/移除提议：改的是既有需求，不新建条目。"""
    target_id = str(cfg.get("target_requirement_id") or "")
    requirement = session.get(ProjectRequirement, target_id) if target_id else None
    if (
        requirement is None
        or requirement.tenant_id != actor.tenant_id
        or requirement.project_id != run.project_id
    ):
        raise not_found("project_requirement", target_id or "(unknown)")
    assert run.project_id is not None  # 需求已校验归属该 run 的项目
    if change_type == "remove":
        updated = project_service.remove_requirement(session, actor, run.project_id, requirement.id)
    else:
        estimate = cfg.get("estimate") if isinstance(cfg.get("estimate"), dict) else None
        if estimate is not None and requirement.atom_version_id is None:
            # 采纳 AI 的改工时提议等同改工时：已有工时被改写必须由组长/评审负责人或管理员确认，
            # 否则商务可以借 AI 提议绕过人工门禁。空工时仍由 AI 直接回填，不受此限。
            if estimate_total(requirement.estimate) > 0 and normalize_estimate(
                estimate
            ) != normalize_estimate(requirement.estimate):
                require_estimate_edit(actor)
        update_payload = ProjectRequirementUpdate(
            name=payload.name or (str(cfg.get("name") or "").strip() or None),
            priority=str(cfg.get("priority") or "").strip() or None,
            description=str(cfg.get("description") or "").strip() or None,
            custom_module_path=str(cfg.get("module_path") or "").strip() or None,
            # 标准功能工时口径由资产库决定，AI 估算不得覆盖已绑定标准功能的工时。
            estimate=estimate if requirement.atom_version_id is None else None,
        )
        updated = project_service.update_requirement(
            session,
            actor,
            run.project_id,
            requirement.id,
            update_payload,
            estimate_source="ai",
        )
    candidate.status = "approved"
    candidate.review_note = payload.note
    _record_review(session, actor, candidate, payload, before, "approve", payload.note)
    _refresh_run_status(session, run)
    session.commit()
    return {
        "candidate": candidate_dict(candidate),
        "requirement": _requirement_summary(updated),
        "change_type": change_type,
    }


def _load_review_target(
    session: Session, actor: Actor, candidate_id: str
) -> tuple[AgentAssemblyCandidate, AgentAssemblyRun]:
    candidate = session.get(AgentAssemblyCandidate, candidate_id)
    if candidate is None or candidate.tenant_id != actor.tenant_id:
        raise not_found("agent_assembly_candidate", candidate_id)
    run = session.get(AgentAssemblyRun, candidate.run_id)
    if run is None or run.tenant_id != actor.tenant_id:
        raise not_found("agent_assembly_run", candidate.run_id)
    return candidate, run


def _reject_candidate(
    session: Session,
    actor: Actor,
    run: AgentAssemblyRun,
    candidate: AgentAssemblyCandidate,
    payload: AssemblyReviewRequest,
    before: dict[str, Any],
) -> dict[str, Any]:
    candidate.status = "rejected"
    candidate.review_note = payload.note
    session.add(candidate)
    _record_review(session, actor, candidate, payload, before, "reject", payload.note)
    if payload.exclude_from_scope and run.project_id:
        # 勾选「本期明确不做」时同步沉淀范围红线记忆，后续装配与质检都会看到。
        cfg = candidate.proposed_config if isinstance(candidate.proposed_config, dict) else {}
        name = (
            str(cfg.get("name") or "").strip()
            or candidate.object_label
            or str(payload.name or "").strip()
            or "该候选功能"
        )
        project_memory_pipeline.record_exclusion_memory(
            session, actor, run.project_id, name=name, note=payload.note
        )
    _refresh_run_status(session, run)
    session.commit()
    return {"candidate": candidate_dict(candidate), "requirement": None}
