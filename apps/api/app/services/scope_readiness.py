"""项目方案就绪门禁：校验闭环审查结论与库外共创工时完整性。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict
from app.models import AgentAssemblyRun, ProjectRequirement
from app.services import closure_review_service, confirmation, project_service
from app.services.common import estimate_total


def _confirmation_questions(session: Session, actor: Actor, project_id: str) -> list[dict]:
    runs = session.exec(
        select(AgentAssemblyRun)
        .where(
            col(AgentAssemblyRun.tenant_id) == actor.tenant_id,
            col(AgentAssemblyRun.project_id) == project_id,
        )
        .order_by(col(AgentAssemblyRun.created_at), col(AgentAssemblyRun.id))
    ).all()
    return [question for run in runs for question in confirmation.run_questions(run)]


def _pending_greenfield_requirements(
    session: Session, tenant_id: str, project_id: str
) -> tuple[int, list[dict[str, str]]]:
    rows = session.exec(
        select(ProjectRequirement)
        .where(
            col(ProjectRequirement.tenant_id) == tenant_id,
            col(ProjectRequirement.project_id) == project_id,
            col(ProjectRequirement.status) == "included",
        )
        .order_by(col(ProjectRequirement.code), col(ProjectRequirement.id))
    ).all()
    pending = [
        {"id": row.id, "code": row.code, "name": row.name}
        for row in rows
        if row.atom_version_id is None and estimate_total(row.estimate) <= 0
    ]
    return len(rows), pending


def _closure_blocker(closure_status: str, verdict: str | None) -> dict[str, str]:
    if closure_status == "unreviewed":
        message = "请先完善功能清单与业务说明，再点击「发起逻辑审查」。"
    elif closure_status == "stale":
        message = "方案口径已更新，请到功能清单点击「复审并评估工时」。"
    elif verdict == "insufficient":
        message = "逻辑审查判定关键依据不足，请补充完整后再复审。"
    else:
        message = "逻辑审查仍有未解决缺口，请先在功能清单补齐并复审通过。"
    return {
        "code": "CLOSURE_REVIEW_NOT_CLOSED",
        "title": "逻辑尚未审查闭环",
        "message": message,
        "target_tab": "scope",
    }


def _collect_blockers(
    *,
    included_count: int,
    question_gate: dict[str, Any],
    closure_status: str,
    closure_verdict: str | None,
    closure_passed: bool,
    pending_estimates: list[dict[str, str]],
) -> list[dict[str, str]]:
    blockers: list[dict[str, str]] = []
    if included_count <= 0:
        blockers.append(
            {
                "code": "NO_INCLUDED_REQUIREMENTS",
                "title": "本期暂无已纳入功能",
                "message": "请先在功能清单中纳入至少 1 项需求。",
                "target_tab": "scope",
            }
        )
    unresolved = question_gate.get("unresolved_count")
    if unresolved is None or unresolved > 0:
        msg = (
            "客户确认记录不完整，请核对必答问题。"
            if unresolved is None
            else f"仍有 {unresolved} 个必答客户问题未确认，请先完成确认。"
        )
        blockers.append(
            {
                "code": "REQUIRED_QUESTIONS_OPEN",
                "title": "必答问题尚未清零",
                "message": msg,
                "target_tab": "scope",
            }
        )
    if included_count > 0 and not closure_passed:
        blockers.append(_closure_blocker(closure_status, closure_verdict))
    if pending_estimates:
        blockers.append(
            {
                "code": "PENDING_GREENFIELD_ESTIMATES",
                "title": "存在待评估的共创工时",
                "message": (
                    f"仍有 {len(pending_estimates)} 项库外共创功能未评估工时，"
                    "请在闭环审查通过后点击「复审并评估工时」。"
                ),
                "target_tab": "scope",
            }
        )
    return blockers


def evaluate_scope_readiness(session: Session, actor: Actor, project_id: str) -> dict[str, Any]:
    """评估项目是否已满足完善逻辑、审查闭环与共创工时完备三项条件。"""
    project_service.require_project_access(session, project_id, actor)
    included_count, pending_estimates = _pending_greenfield_requirements(
        session, actor.tenant_id, project_id
    )
    questions = _confirmation_questions(session, actor, project_id)
    question_gate = confirmation.gate(questions)
    closure = closure_review_service.get_closure_review(session, actor, project_id)
    closure_status = str(closure.get("status") or "unreviewed")
    review = closure.get("review")
    closure_verdict = review.get("verdict") if isinstance(review, dict) else None
    closure_passed = closure_status == "current" and closure_verdict == "closed"
    questions_cleared = question_gate.get("unresolved_count") == 0
    estimates_completed = included_count > 0 and not pending_estimates
    blockers = _collect_blockers(
        included_count=included_count,
        question_gate=question_gate,
        closure_status=closure_status,
        closure_verdict=closure_verdict,
        closure_passed=closure_passed,
        pending_estimates=pending_estimates,
    )
    return {
        "included_count": included_count,
        "has_included": included_count > 0,
        "unresolved_question_count": question_gate.get("unresolved_count"),
        "questions_cleared": questions_cleared,
        "closure_status": closure_status,
        "closure_verdict": closure_verdict,
        "closure_passed": closure_passed,
        "pending_estimate_count": len(pending_estimates),
        "pending_estimate_requirements": pending_estimates,
        "estimates_completed": estimates_completed,
        "ready": bool(
            included_count > 0 and questions_cleared and closure_passed and estimates_completed
        ),
        "blockers": blockers,
    }


def require_scope_ready(
    session: Session,
    actor: Actor,
    project_id: str,
    *,
    scene_label: str,
) -> dict[str, Any]:
    """下游硬门禁：未通过闭环审查或仍有待评估共创工时时明确拒绝放行。"""
    readiness = evaluate_scope_readiness(session, actor, project_id)
    if readiness["ready"]:
        return readiness
    first = readiness["blockers"][0]
    code = first["code"]
    message = f"当前还不能{scene_label}：{first['message']}"
    if code == "NO_INCLUDED_REQUIREMENTS":
        raise bad_request(code, message)
    raise conflict(code, message, details=readiness)


__all__ = ["evaluate_scope_readiness", "require_scope_ready"]
