"""澄清问题的答复与批量默认处置（从 project_review_service 拆出）。

答复澄清问题即拍板：答案同步沉淀为项目决策记忆（project_memory_pipeline），
同问题再次确认自动取代旧口径；批量默认处置只兜底、不沉淀。
"""

from __future__ import annotations

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import forbidden, not_found
from app.models import AgentAssemblyRun
from app.services import (
    audit_service,
    confirmation,
    project_memory_pipeline,
    project_service,
    question_writeback,
)
from app.services.project_review_common import _can_submit_review


def update_question(
    session: Session, actor: Actor, project_id: str, run_id: str, index: int, payload
):
    project_service.require_project_access(session, project_id, actor)
    if not _can_submit_review(actor):
        raise forbidden("QUESTION_UPDATE_FORBIDDEN", "当前角色不能代客户确认问题")
    project_service.ensure_editable(session, project_id, actor.tenant_id)
    run = session.get(AgentAssemblyRun, run_id)
    if (
        not run
        or run.tenant_id != actor.tenant_id
        or run.project_id != project_id
        or not 0 <= index < len(run.assistant_questions or [])
    ):
        raise not_found("confirmation_question", f"{run_id}/{index}")
    decisions = dict(run.question_decisions or {})
    decision = dict(decisions.get(str(index), {}))
    if payload.required is not None:
        decision["required"] = payload.required
    if "answer" in payload.model_fields_set:
        decision["answer"] = (payload.answer or "").strip() or None
    decision["updated_by"] = actor.id
    decisions[str(index)] = decision
    run.question_decisions = decisions
    session.add(run)
    audit_service.record(
        session,
        actor,
        object_type="agent_assembly_run",
        object_id=run.id,
        action="question_updated",
        after={"index": index, **decision},
    )
    if decision.get("answer"):
        # 答复澄清问题即拍板：同步沉淀为生效决策记忆（同问题再次确认自动取代旧口径）。
        answer = str(decision["answer"])
        question = confirmation.question_text(run, index)
        if question:
            project_memory_pipeline.upsert_question_memory(
                session,
                actor,
                project_id,
                question=question,
                answer=answer,
            )
        structured = question_writeback.structured_project_update(
            confirmation.question_kind(run, index), answer
        )
        if structured is not None:
            # 端点 / 技术栈类问题：答案同步写回项目属性（走统一更新服务，带审计与档案记忆同步）。
            project_service.update_project(session, actor, project_id, structured)
    session.commit()
    return decision


def resolve_default_questions(
    session: Session,
    actor: Actor,
    project_id: str,
    *,
    keep_latest: int = 0,
    default_answer: str = "已按行业常规默认做法处理",
) -> dict:
    """Batch-resolve unresolved confirmation questions with a sensible default."""
    project_service.require_project_access(session, project_id, actor)
    if not _can_submit_review(actor):
        raise forbidden("QUESTION_UPDATE_FORBIDDEN", "当前角色不能代客户确认问题")
    project_service.ensure_editable(session, project_id, actor.tenant_id)
    runs = list(
        session.exec(
            select(AgentAssemblyRun)
            .where(
                AgentAssemblyRun.tenant_id == actor.tenant_id,
                AgentAssemblyRun.project_id == project_id,
            )
            .order_by(col(AgentAssemblyRun.created_at), col(AgentAssemblyRun.id))
        ).all()
    )
    unresolved_refs: list[tuple[AgentAssemblyRun, int]] = []
    for run in runs:
        for question in confirmation.run_questions(run):
            if question["required"] and not (question.get("answer") or "").strip():
                unresolved_refs.append((run, question["index"]))
    keep = max(0, int(keep_latest))
    targets = unresolved_refs[:-keep] if keep > 0 else unresolved_refs
    touched_runs: dict[str, AgentAssemblyRun] = {}
    for run, index in targets:
        decisions = dict(run.question_decisions or {})
        decision = dict(decisions.get(str(index), {}))
        decision["required"] = False
        decision["answer"] = default_answer
        decision["updated_by"] = actor.id
        decisions[str(index)] = decision
        run.question_decisions = decisions
        touched_runs[run.id] = run
    for run in touched_runs.values():
        session.add(run)
    if targets:
        audit_service.record(
            session,
            actor,
            object_type="project",
            object_id=project_id,
            action="questions_resolved_defaults",
            after={"resolved_count": len(targets), "keep_latest": keep},
        )
        session.commit()
    return {
        "resolved_count": len(targets),
        "remaining_required": len(unresolved_refs) - len(targets),
    }
