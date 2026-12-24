"""方案闭环后统一批量评估库外共创工时，以及「复审并评估工时」联合编排。"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlmodel import Session

from app.core.actor import Actor
from app.core.errors import conflict
from app.services import (
    ai_estimate_service,
    closure_review_service,
    project_service,
    scope_readiness,
)


def _error_detail_message(exc: HTTPException) -> str:
    detail = exc.detail
    if isinstance(detail, dict):
        message = detail.get("message")
        if isinstance(message, str) and message.strip():
            return message.strip()
    return str(detail or "工时估算失败")


def estimate_pending_greenfield(
    session: Session,
    actor: Actor,
    project_id: str,
    *,
    model: str | None = None,
) -> dict[str, Any]:
    """为闭环通过后所有尚无工时的库外共创功能统一生成五岗位工时。"""
    project_service.require_project_access(session, project_id, actor)
    project_service.ensure_editable(session, project_id, actor.tenant_id)
    readiness = scope_readiness.evaluate_scope_readiness(session, actor, project_id)
    if not readiness["has_included"]:
        raise conflict("NO_INCLUDED_REQUIREMENTS", "当前暂无已纳入需求，无法评估工时")
    if not readiness["closure_passed"]:
        raise conflict(
            "CLOSURE_REVIEW_NOT_CLOSED",
            "请先完成逻辑审查并确认范围已闭环，再统一评估共创工时",
            details=readiness,
        )

    pending = list(readiness["pending_estimate_requirements"])
    estimated: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    for item in pending:
        try:
            result = ai_estimate_service.estimate_requirement(
                session, actor, project_id, item["id"], model=model
            )
            estimated.append(result)
        except HTTPException as exc:
            session.rollback()
            failed.append(
                {
                    "id": item["id"],
                    "code": item["code"],
                    "name": item["name"],
                    "message": _error_detail_message(exc),
                }
            )

    updated_readiness = scope_readiness.evaluate_scope_readiness(session, actor, project_id)
    return {
        "total_pending": len(pending),
        "estimated_count": len(estimated),
        "failed_count": len(failed),
        "estimated": estimated,
        "failed": failed,
        "readiness": updated_readiness,
    }


def review_and_estimate(
    session: Session,
    actor: Actor,
    project_id: str,
    *,
    model: str | None = None,
    extra_instruction: str | None = None,
) -> dict[str, Any]:
    """先执行闭环审查；仅当审查通过（closed）时，再统一评估待算共创工时。"""
    closure_result = closure_review_service.run_closure_review(
        session,
        actor,
        project_id,
        model=model,
        extra_instruction=extra_instruction,
    )
    verdict = (closure_result.get("review") or {}).get("verdict")
    is_closed = closure_result.get("status") == "current" and verdict == "closed"
    estimation: dict[str, Any] | None = None
    if is_closed:
        readiness = scope_readiness.evaluate_scope_readiness(session, actor, project_id)
        if readiness["pending_estimate_count"] > 0:
            estimation = estimate_pending_greenfield(session, actor, project_id, model=model)
            readiness = estimation["readiness"]
        else:
            estimation = {
                "total_pending": 0,
                "estimated_count": 0,
                "failed_count": 0,
                "estimated": [],
                "failed": [],
                "readiness": readiness,
            }
    else:
        readiness = scope_readiness.evaluate_scope_readiness(session, actor, project_id)

    return {
        **closure_result,
        "readiness": readiness,
        "estimation": estimation,
    }


__all__ = ["estimate_pending_greenfield", "review_and_estimate"]
