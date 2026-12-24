from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyReview,
    AgentAssemblyRun,
    Atom,
    Project,
)
from app.models.source import PROJECT_STAGE_LEAD, PROJECT_STAGE_SCOPING
from app.schemas.capability import AssemblyReviewRequest
from app.services import agent_assembly_review, project_service
from app.services.agent_assembly_review import candidate_dict
from app.services.agent_assembly_review_actions import (
    _apply_slot_values,
    _find_duplicate_requirement,
    _load_review_target,
    _refresh_run_status,
    _reject_candidate,
    _review_change_candidate,
    _supersede_duplicate,
)
from app.services.agent_assembly_runs import (
    _require_run_access,
)


def review_candidate(
    session: Session,
    actor: Actor,
    candidate_id: str,
    payload: AssemblyReviewRequest,
) -> dict[str, Any]:
    candidate, run = _load_review_target(session, actor, candidate_id)
    # Access check precedes status/conflict checks so a transfer cannot leak
    # whether an invisible candidate was already reviewed.
    _require_run_access(session, run, actor)

    project_service.ensure_editable(session, run.project_id, actor.tenant_id)
    # Serialize all decisions for one run, then lock/refresh the candidate.
    # This gives concurrent approve/reject exactly one terminal decision.
    session.exec(
        select(AgentAssemblyRun)
        .where(
            AgentAssemblyRun.id == run.id,
            AgentAssemblyRun.tenant_id == actor.tenant_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    candidate = session.exec(
        select(AgentAssemblyCandidate)
        .where(
            AgentAssemblyCandidate.id == candidate_id,
            AgentAssemblyCandidate.tenant_id == actor.tenant_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    if candidate.status in {"approved", "rejected", "superseded"}:
        raise conflict("CANDIDATE_ALREADY_REVIEWED", "Candidate already reviewed")

    before = candidate_dict(candidate)
    if payload.decision == "reject":
        return _reject_candidate(session, actor, run, candidate, payload, before)

    if payload.slot_values:
        _apply_slot_values(session, candidate, run, payload.slot_values)
    blocking_missing = [slot for slot in (candidate.missing_slots or []) if slot != "atom_instance"]
    if blocking_missing and not payload.force:
        raise bad_request(
            "CANDIDATE_REVIEW_REQUIRED",
            f"Candidate still has missing slots: {', '.join(blocking_missing)}",
        )
    if not run.project_id:
        raise bad_request("PROJECT_REQUIRED", "Assembly run is not attached to a project")
    project = session.get(Project, run.project_id)
    if project is None or project.tenant_id != actor.tenant_id:
        raise not_found("project", run.project_id)
    cfg = candidate.proposed_config if isinstance(candidate.proposed_config, dict) else {}
    change_type = str(cfg.get("change_type") or "add")
    if change_type in ("update", "remove"):
        return _review_change_candidate(
            session, actor, run, candidate, payload, before, change_type, cfg
        )
    duplicate = _find_duplicate_requirement(
        session, actor, project.id, candidate, cfg, payload.name
    )
    if duplicate is not None:
        return _supersede_duplicate(session, actor, run, candidate, payload, before, duplicate)
    atom = session.get(Atom, candidate.atom_id) if candidate.atom_id else None
    confirmation = {
        "kind": "agent_assembly_confirmation",
        "run_id": run.id,
        "candidate_id": candidate.id,
        "original_text": run.input_text,
        "fields": candidate.proposed_config.get("fields")
        or candidate.proposed_config.get("columns")
        or [],
        "permissions": (run.intent or {}).get("permissions") or [],
        "rules": (run.intent or {}).get("rules") or [],
        "constraints": candidate.proposed_config.get("constraints") or [],
    }
    req_payload = agent_assembly_review.build_requirement_payload(
        session, actor, run, candidate, payload, confirmation, atom
    )
    requirement = project_service.add_requirement(
        session,
        actor,
        project.id,
        req_payload,
        commit=False,
    )
    candidate.status = "approved"
    candidate.review_note = payload.note
    session.add(candidate)
    session.add(
        AgentAssemblyReview(
            tenant_id=actor.tenant_id,
            candidate_id=candidate.id,
            reviewer_id=actor.user_id,
            decision="approve",
            note=payload.note,
            before=before,
            after=candidate_dict(candidate),
        )
    )
    _refresh_run_status(session, run)
    if project.stage in (PROJECT_STAGE_LEAD, "draft", "assembling"):
        project.stage = PROJECT_STAGE_SCOPING
        session.add(project)
    session.commit()
    return {
        "candidate": candidate_dict(candidate),
        "requirement": {
            "id": requirement.id,
            "code": requirement.code,
            "name": requirement.name,
            "origin": requirement.origin,
            "atom_version_id": requirement.atom_version_id,
            "custom_module_path": requirement.custom_module_path,
            "estimate": requirement.estimate,
            "project_id": requirement.project_id,
            "capability_template_id": requirement.capability_template_id,
            "capability_template_version_id": requirement.capability_template_version_id,
            "module_id": requirement.module_id,
            "source": requirement.source,
        },
    }
