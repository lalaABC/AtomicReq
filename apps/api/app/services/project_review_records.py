"""评审记录的读模型：提交留言回捞、用户显示名解析与评审序列化。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.models import AppUser, AuditEvent, ProjectReview, ProjectReviewAdjustment
from app.services import confirmation


def _resolve_user_names(session: Session, tenant_id: str, user_ids: set[str]) -> dict[str, str]:
    clean_ids = {uid for uid in user_ids if uid and uid not in {"migration", "dev-admin"}}
    names: dict[str, str] = {"dev-admin": "系统管理员"}
    if clean_ids:
        rows = session.exec(
            select(AppUser).where(
                AppUser.tenant_id == tenant_id,
                col(AppUser.id).in_(clean_ids),
            )
        ).all()
        for row in rows:
            names[row.id] = row.display_name
    return names


def _resolve_submit_comments(
    session: Session, tenant_id: str, review_ids: set[str]
) -> dict[str, str | None]:
    if not review_ids:
        return {}
    events = session.exec(
        select(AuditEvent).where(
            AuditEvent.tenant_id == tenant_id,
            AuditEvent.object_type == "project_review",
            AuditEvent.action == "submitted",
            col(AuditEvent.object_id).in_(review_ids),
        )
    ).all()
    result: dict[str, str | None] = {}
    for ev in events:
        if isinstance(ev.after, dict) and "submit_comment" in ev.after:
            val = ev.after.get("submit_comment")
            cleaned = val.strip() if isinstance(val, str) and val.strip() else None
            result[ev.object_id] = cleaned
    return result


def _review_dict(
    review: ProjectReview,
    adjustments: list[ProjectReviewAdjustment] | None = None,
    locked_questions: list | None = None,
    *,
    user_names: dict[str, str] | None = None,
    submit_comment: str | None = None,
) -> dict[str, Any]:
    evidence = (
        (review.approved_snapshot or {}).get("confirmation_questions")
        if review.status == "approved"
        else locked_questions
    )
    names = user_names or {}
    is_pending = review.status in {"submitted", "pending_approval"}
    resolved_submit_comment = review.comment if is_pending else submit_comment
    decision_comment = None if is_pending else review.comment
    payload = {
        "id": review.id,
        "project_id": review.project_id,
        "baseline_id": review.baseline_id,
        "version": review.version,
        "status": review.status,
        "confirmation_evidence": confirmation.evidence_status(evidence),
        "submitted_by": review.submitted_by,
        "submitted_by_name": names.get(review.submitted_by or "") if review.submitted_by else None,
        "submitted_at": review.submitted_at.isoformat() if review.submitted_at else None,
        "reviewed_by": review.reviewed_by,
        "reviewed_by_name": names.get(review.reviewed_by or "") if review.reviewed_by else None,
        "reviewed_at": review.reviewed_at.isoformat() if review.reviewed_at else None,
        "submit_comment": resolved_submit_comment,
        "decision_comment": decision_comment,
        "comment": review.comment,
        "baseline_hash": review.baseline_hash,
        "approved_hash": review.approved_hash,
        "total_hours_before": review.total_hours_before,
        "total_hours_after": review.total_hours_after,
        "created_at": review.created_at.isoformat() if review.created_at else None,
        "updated_at": review.updated_at.isoformat() if review.updated_at else None,
    }
    if adjustments is not None:
        payload["adjustments"] = [
            {
                "id": item.id,
                "requirement_id": item.requirement_id,
                "requirement_code": item.requirement_code,
                "requirement_name": item.requirement_name,
                "role": item.role,
                "before_hours": item.before_hours,
                "after_hours": item.after_hours,
                "reason": item.reason,
                "reviewer_id": item.reviewer_id,
                "created_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in adjustments
        ]
    return payload
