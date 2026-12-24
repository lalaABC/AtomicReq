"""Review decision persistence helpers."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlmodel import Session

from app.core.actor import Actor
from app.models import Baseline, Project, ProjectReview, ProjectReviewAdjustment
from app.services import audit_service
from app.services.common import estimate_totals, round_hours


def reject_review(
    session: Session,
    actor: Actor,
    review: ProjectReview,
    project: Project,
    latest: ProjectReview | None,
    baseline: Baseline,
    comment: str | None,
    now: datetime,
    review_dict: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    review.status = "rejected"
    review.reviewed_by = actor.id
    review.reviewed_at = now
    review.comment = comment
    review.updated_at = now
    if latest and latest.id == review.id:
        project.stage = "scoping"
        project.updated_at = now
        session.add(project)
    session.add(review)
    audit_service.record(
        session,
        actor,
        object_type="project_review",
        object_id=review.id,
        action="rejected",
        reason=comment,
        before={"status": "submitted"},
        after={"status": "rejected", "baseline_hash": review.baseline_hash},
    )
    session.commit()
    session.refresh(review)
    return review_dict(review, [], baseline.snapshot.get("confirmation_questions"))


def apply_adjustments(
    session: Session,
    actor: Actor,
    review: ProjectReview,
    snapshot: dict[str, Any],
    adjustments: list[dict[str, Any]],
    now: datetime,
    validate_adjustment: Callable[..., tuple[dict, dict, dict, list]],
) -> tuple[list[ProjectReviewAdjustment], dict[str, float], float]:
    changed_rows: list[ProjectReviewAdjustment] = []
    seen: set[tuple[str, str]] = set()
    for raw in adjustments:
        changed_rows.extend(
            _adjustment_rows(session, actor, review, snapshot, raw, now, seen, validate_adjustment)
        )
    totals = estimate_totals(
        item.get("estimate")
        for item in snapshot.get("requirements") or []
        if isinstance(item, dict) and item.get("status") == "included"
    )
    total_hours = round_hours(sum(totals.values()))
    snapshot["totals"] = totals
    snapshot["total_hours"] = total_hours
    return changed_rows, totals, total_hours


def _adjustment_rows(
    session,
    actor,
    review,
    snapshot,
    raw,
    now,
    seen,
    validate_adjustment,
):
    requirement_id = str(raw.get("requirement_id") or "")
    estimate = raw.get("estimate") if isinstance(raw.get("estimate"), dict) else {}
    reason = str(raw.get("reason") or "")
    item, _before, after, changed = validate_adjustment(
        session, snapshot, requirement_id, estimate, reason
    )
    rows = []
    for role, before_hours, after_hours in changed:
        key = (requirement_id, role)
        if key in seen:
            from app.core.errors import conflict

            raise conflict(
                "REVIEW_ADJUSTMENT_DUPLICATE",
                f"Duplicate adjustment for {requirement_id}/{role}",
            )
        seen.add(key)
        row = ProjectReviewAdjustment(
            tenant_id=actor.tenant_id,
            review_id=review.id,
            requirement_id=requirement_id,
            requirement_code=item.get("code"),
            requirement_name=item.get("name"),
            role=role,
            before_hours=before_hours,
            after_hours=after_hours,
            reason=reason.strip(),
            reviewer_id=actor.id,
            created_at=now,
        )
        session.add(row)
        rows.append(row)
        audit_service.record(
            session,
            actor,
            object_type="project_review_adjustment",
            object_id=row.id,
            action="changed",
            before={"requirement_id": requirement_id, "role": role, "hours": before_hours},
            after={"requirement_id": requirement_id, "role": role, "hours": after_hours},
            reason=reason.strip(),
        )
    item["estimate"] = after
    item["estimate_total"] = round_hours(sum(after.values()))
    return rows
