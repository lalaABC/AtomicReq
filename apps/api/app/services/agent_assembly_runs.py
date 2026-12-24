from __future__ import annotations

from typing import Any

from sqlalchemy import and_, or_
from sqlmodel import Session, col, select

from app.core.actor import ROLE_ADMIN, Actor
from app.core.errors import not_found
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyRun,
    Atom,
    AtomVersion,
    CapabilityTemplate,
)
from app.services import confirmation, project_service
from app.services.agent_assembly_review import candidate_dict


def question_summary(session: Session, actor: Actor) -> dict:
    """Count unresolved confirmations across all accessible project conversations."""
    visible_project_ids = project_service.visible_project_ids_statement(actor)
    runs = session.exec(
        select(AgentAssemblyRun).where(
            AgentAssemblyRun.tenant_id == actor.tenant_id,
            col(AgentAssemblyRun.project_id).in_(visible_project_ids),
        )
    ).all()
    total = 0
    projects = {}
    for run in runs:
        unanswered = confirmation.gate(confirmation.run_questions(run))["unresolved_count"]
        if unanswered:
            total += unanswered
            projects[run.project_id] = projects.get(run.project_id, 0) + unanswered
    return {
        "total_questions": total,
        "projects_with_questions": len(projects),
        "by_project": projects,
    }


def _run_dict(run: AgentAssemblyRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "project_id": run.project_id,
        "idempotency_key": run.idempotency_key,
        "input_text": run.input_text,
        "intent": run.intent,
        "assistant_text": run.assistant_text,
        "assistant_questions": run.assistant_questions or [],
        "assistant_flows": run.assistant_flows or [],
        "model": run.model,
        "status": run.status,
        "error": run.error,
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }


def _require_run_access(session: Session, run: AgentAssemblyRun, actor: Actor) -> AgentAssemblyRun:
    if run.project_id:
        project_service.require_project_access(session, run.project_id, actor)
    elif actor.role != ROLE_ADMIN and run.actor_id != actor.user_id:
        raise not_found("agent_assembly_run", run.id)
    return run


def get_run(session: Session, actor: Actor, run_id: str) -> dict[str, Any]:
    run = session.get(AgentAssemblyRun, run_id)
    if run is None or run.tenant_id != actor.tenant_id:
        raise not_found("agent_assembly_run", run_id)
    _require_run_access(session, run, actor)
    candidates = session.exec(
        select(AgentAssemblyCandidate)
        .where(AgentAssemblyCandidate.run_id == run_id)
        .order_by(col(AgentAssemblyCandidate.created_at), AgentAssemblyCandidate.id)
    ).all()
    payload = []
    for candidate in candidates:
        template = session.get(CapabilityTemplate, candidate.template_id)
        atom = session.get(Atom, candidate.atom_id) if candidate.atom_id else None
        version = (
            session.get(AtomVersion, candidate.atom_version_id)
            if candidate.atom_version_id
            else None
        )
        payload.append(candidate_dict(candidate, template=template, atom=atom, version=version))
    return {"run": _run_dict(run), "candidates": payload}


def list_runs(
    session: Session,
    actor: Actor,
    *,
    project_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    statement = select(AgentAssemblyRun).where(AgentAssemblyRun.tenant_id == actor.tenant_id)
    if project_id:
        project_service.require_project_access(session, project_id, actor)
        statement = statement.where(AgentAssemblyRun.project_id == project_id)
    elif actor.role != ROLE_ADMIN:
        visible_project_ids = project_service.visible_project_ids_statement(actor)
        statement = statement.where(
            or_(
                and_(
                    col(AgentAssemblyRun.project_id).is_(None),
                    col(AgentAssemblyRun.actor_id) == actor.user_id,
                ),
                col(AgentAssemblyRun.project_id).in_(visible_project_ids),
            )
        )
    if status:
        statement = statement.where(AgentAssemblyRun.status == status)
    rows = list(
        session.exec(
            statement.order_by(col(AgentAssemblyRun.created_at).desc(), AgentAssemblyRun.id)
            .offset(offset)
            .limit(limit)
        ).all()
    )
    return [_run_dict(row) for row in rows]


def list_run_candidates(session: Session, actor: Actor, run_id: str) -> list[dict[str, Any]]:
    return get_run(session, actor, run_id)["candidates"]


def get_candidate(session: Session, actor: Actor, candidate_id: str) -> dict[str, Any]:
    candidate = session.get(AgentAssemblyCandidate, candidate_id)
    if candidate is None or candidate.tenant_id != actor.tenant_id:
        raise not_found("agent_assembly_candidate", candidate_id)
    run = session.get(AgentAssemblyRun, candidate.run_id)
    if run is None or run.tenant_id != actor.tenant_id:
        raise not_found("agent_assembly_run", candidate.run_id)
    _require_run_access(session, run, actor)
    template = session.get(CapabilityTemplate, candidate.template_id)
    atom = session.get(Atom, candidate.atom_id) if candidate.atom_id else None
    version = (
        session.get(AtomVersion, candidate.atom_version_id) if candidate.atom_version_id else None
    )
    return candidate_dict(candidate, template=template, atom=atom, version=version)


def review_queue(
    session: Session,
    actor: Actor,
    limit: int = 50,
    project_id: str | None = None,
) -> list[dict[str, Any]]:
    statement = (
        select(AgentAssemblyCandidate)
        .join(AgentAssemblyRun, col(AgentAssemblyRun.id) == AgentAssemblyCandidate.run_id)
        .where(
            AgentAssemblyCandidate.tenant_id == actor.tenant_id,
            AgentAssemblyRun.tenant_id == actor.tenant_id,
            col(AgentAssemblyCandidate.status).in_(["pending_review", "review_required"]),
        )
    )
    if actor.role != ROLE_ADMIN:
        visible_project_ids = project_service.visible_project_ids_statement(actor)
        statement = statement.where(
            or_(
                and_(
                    col(AgentAssemblyRun.project_id).is_(None),
                    col(AgentAssemblyRun.actor_id) == actor.user_id,
                ),
                col(AgentAssemblyRun.project_id).in_(visible_project_ids),
            )
        )
    if project_id:
        # 项目级待审池：清单不再随选中轮次切换，未采纳候选跨轮持续可见。
        statement = statement.where(AgentAssemblyRun.project_id == project_id)
    candidates = session.exec(
        statement.order_by(
            col(AgentAssemblyCandidate.created_at).desc(), AgentAssemblyCandidate.id
        ).limit(limit)
    ).all()
    result = []
    for candidate in candidates:
        template = session.get(CapabilityTemplate, candidate.template_id)
        atom = session.get(Atom, candidate.atom_id) if candidate.atom_id else None
        version = (
            session.get(AtomVersion, candidate.atom_version_id)
            if candidate.atom_version_id
            else None
        )
        run = session.get(AgentAssemblyRun, candidate.run_id)
        result.append(
            {
                **candidate_dict(candidate, template=template, atom=atom, version=version),
                "run_status": run.status if run else None,
                "project_id": run.project_id if run else None,
            }
        )
    return result
