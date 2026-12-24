"""评审批准/驳回决策流程。"""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.models import Baseline, ProjectReview
from app.models.source import PROJECT_STAGE_APPROVED
from app.services import audit_service, project_service
from app.services.common import canonical_hash, normalize_estimate, round_hours
from app.services.project_review_common import (
    ESTIMATE_ROLES,
    _can_decide_review,
    _included_items,
    _require_review,
)
from app.services.project_review_decision import apply_adjustments, reject_review
from app.services.project_review_promotion import _create_promotion_candidates_for_approved_review
from app.services.project_review_records import (
    _resolve_submit_comments,
    _resolve_user_names,
    _review_dict,
)


def _validate_adjustment(
    session: Session,
    snapshot: dict[str, Any],
    requirement_id: str,
    estimate: dict[str, Any],
    reason: str,
) -> tuple[dict[str, Any], dict[str, float], dict[str, float], list[tuple[str, float, float]]]:
    item = next(
        (row for row in _included_items(snapshot) if row.get("requirement_id") == requirement_id),
        None,
    )
    if item is None:
        raise bad_request(
            "REVIEW_REQUIREMENT_NOT_INCLUDED", f"{requirement_id} is not an included locked row"
        )
    if not str(reason or "").strip():
        raise bad_request("REVIEW_REASON_REQUIRED", "Every changed hour requires a reason")
    unknown = set(estimate) - set(ESTIMATE_ROLES)
    if unknown:
        raise bad_request("REVIEW_INVALID_ROLE", f"Unknown roles: {sorted(unknown)}")
    before = normalize_estimate(item.get("estimate") or {})
    after = dict(before)
    for role in ESTIMATE_ROLES:
        if role not in estimate:
            continue
        value = estimate[role]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise bad_request("REVIEW_INVALID_HOURS", f"{role} must be a non-negative number")
        after[role] = round_hours(float(value))
    for role in ESTIMATE_ROLES:
        after.setdefault(role, 0.0)
    changed = [
        (role, round_hours(before.get(role, 0.0)), round_hours(after.get(role, 0.0)))
        for role in ESTIMATE_ROLES
        if round_hours(before.get(role, 0.0)) != round_hours(after.get(role, 0.0))
    ]
    if not changed:
        raise bad_request("REVIEW_NO_CHANGE", "Adjustment does not change any role hours")
    return item, before, after, changed


def decide_review(
    session: Session,
    actor: Actor,
    project_id: str,
    review_id: str,
    *,
    approve: bool,
    comment: str | None = None,
    adjustments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    review = _require_review(session, project_id, review_id, actor)
    if not _can_decide_review(actor):
        raise forbidden(
            "REVIEW_DECISION_FORBIDDEN", "Only reviewer/admin can decide a locked review"
        )
    project = project_service.lock_project(session, project_id, actor.tenant_id)
    latest = project_service.latest_review(session, project)
    review = session.exec(
        select(ProjectReview)
        .where(ProjectReview.id == review.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    if review.status not in {"submitted", "pending_approval"}:
        raise conflict("REVIEW_ALREADY_DECIDED", f"Review is already {review.status}")
    baseline = session.get(Baseline, review.baseline_id)
    if baseline is None or baseline.tenant_id != actor.tenant_id:
        raise not_found("baseline", review.baseline_id)
    if canonical_hash(baseline.snapshot) != review.baseline_hash:
        raise conflict("REVIEW_BASELINE_MISMATCH", "Locked baseline content hash no longer matches")
    now = datetime.now(UTC)
    if not approve:
        res = reject_review(
            session, actor, review, project, latest, baseline, comment, now, _review_dict
        )
        user_names = _resolve_user_names(
            session,
            actor.tenant_id,
            {uid for uid in (review.submitted_by, review.reviewed_by) if uid},
        )
        res["submitted_by_name"] = user_names.get(review.submitted_by or "")
        res["reviewed_by_name"] = user_names.get(review.reviewed_by or "")
        return res

    snapshot = deepcopy(baseline.snapshot)
    changed_rows, totals, total_hours = apply_adjustments(
        session, actor, review, snapshot, adjustments or [], now, _validate_adjustment
    )
    review.status = "approved"
    if review.submitted_by in (None, "migration"):
        review.submitted_by = actor.id
        review.submitted_at = now
    review.reviewed_by = actor.id
    review.reviewed_at = now
    review.comment = comment
    review.approved_snapshot = snapshot
    review.approved_hash = canonical_hash(snapshot)
    review.total_hours_after = total_hours
    review.updated_at = now
    if latest and latest.id == review.id:
        project.stage = PROJECT_STAGE_APPROVED
        project.updated_at = now
        session.add(project)
    session.add(review)
    promotion_candidates_created = _create_promotion_candidates_for_approved_review(
        session, actor, project, review, snapshot
    )
    audit_service.record(
        session,
        actor,
        object_type="project_review",
        object_id=review.id,
        action="approved",
        after={
            "status": "approved",
            "baseline_hash": review.baseline_hash,
            "approved_hash": review.approved_hash,
            "total_hours_before": review.total_hours_before,
            "total_hours_after": total_hours,
            "adjustments": len(changed_rows),
            "totals": totals,
            "promotion_candidates_created": promotion_candidates_created,
        },
    )
    session.commit()
    session.refresh(review)
    user_names = _resolve_user_names(
        session, actor.tenant_id, {uid for uid in (review.submitted_by, review.reviewed_by) if uid}
    )
    submit_comments = _resolve_submit_comments(session, actor.tenant_id, {review.id})
    result = _review_dict(
        review,
        changed_rows,
        user_names=user_names,
        submit_comment=submit_comments.get(review.id),
    )
    result["promotion_candidates_created"] = promotion_candidates_created
    return result
