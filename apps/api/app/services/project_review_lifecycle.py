"""评审提交、列表、详情、确认信息与修订入口。"""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from typing import Any, cast

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, forbidden
from app.models import (
    AgentAssemblyRun,
    Baseline,
    Project,
    ProjectRequirement,
    ProjectReview,
    ProjectReviewAdjustment,
)
from app.models.source import (
    PROJECT_STAGE_REVIEW,
    PROJECT_STAGE_SCOPING,
)
from app.services import (
    audit_service,
    baseline_service,
    confirmation,
    project_service,
    scope_readiness,
)
from app.services.common import canonical_hash
from app.services.project_review_common import (
    _can_submit_review,
    _included_items,
    _require_review,
    _sync_snapshot_totals,
    _totals,
)
from app.services.project_review_records import (
    _resolve_submit_comments,
    _resolve_user_names,
    _review_dict,
)
from app.services.project_review_snapshot import (
    _approved_hours,
    _verify_approved,
    approved_hours_diagnostic,
)


def submit_review(
    session: Session, actor: Actor, project_id: str, comment: str | None = None
) -> dict[str, Any]:
    project_service.require_project_access(session, project_id, actor)
    if not _can_submit_review(actor):
        raise forbidden("REVIEW_SUBMIT_FORBIDDEN", "Only bd/pm/admin can submit a locked review")
    project = project_service.lock_project(session, project_id, actor.tenant_id)
    active = session.exec(
        select(ProjectReview).where(
            ProjectReview.tenant_id == actor.tenant_id,
            ProjectReview.project_id == project_id,
            ProjectReview.status == "submitted",
        )
    ).first()
    if active is not None:
        raise conflict(
            "REVIEW_ALREADY_SUBMITTED", f"Review {active.id} is already awaiting decision"
        )
    project_service.ensure_editable(session, project_id, actor.tenant_id)
    questions = confirmation_questions(session, actor, project_id)
    gate = confirmation.gate(questions)
    if gate["unresolved_count"] is None:
        raise conflict(
            "CONFIRMATION_EVIDENCE_UNKNOWN", "客户确认记录不完整，请补核必答题", details=gate
        )
    if gate["unresolved_count"]:
        raise conflict(
            "REQUIRED_QUESTIONS_OPEN",
            f"仍有 {gate['unresolved_count']} 个必答客户问题未确认",
            details=gate,
        )
    included_count = session.exec(
        select(func.count())
        .select_from(ProjectRequirement)
        .where(
            ProjectRequirement.tenant_id == actor.tenant_id,
            ProjectRequirement.project_id == project_id,
            ProjectRequirement.status == "included",
        )
    ).one()
    if not int(included_count or 0):
        raise bad_request(
            "NO_INCLUDED_REQUIREMENTS", "Project has no included requirements to lock"
        )
    scope_readiness.require_scope_ready(session, actor, project_id, scene_label="提交定稿锁版评审")

    snapshot = baseline_service.build_snapshot(session, project_id, "D", actor.tenant_id)
    snapshot["confirmation_questions"] = questions
    _sync_snapshot_totals(snapshot)
    baseline_hash = canonical_hash(snapshot)
    now = datetime.now(UTC)
    previous = session.exec(
        select(func.max(ProjectReview.version)).where(
            ProjectReview.tenant_id == actor.tenant_id,
            ProjectReview.project_id == project_id,
        )
    ).one()
    version = int(previous or 0) + 1
    baseline = Baseline(
        tenant_id=actor.tenant_id,
        project_id=project_id,
        kind="D",
        version=f"R{version}",
        snapshot=snapshot,
        content_hash=baseline_hash,
        created_at=now,
    )
    session.add(baseline)
    session.flush()
    baseline_service._write_baseline_items(session, baseline, snapshot)
    totals, total_hours = _totals(_included_items(snapshot))
    review = ProjectReview(
        tenant_id=actor.tenant_id,
        project_id=project_id,
        baseline_id=baseline.id,
        version=version,
        status="submitted",
        submitted_by=actor.id,
        submitted_at=now,
        comment=comment,
        baseline_hash=baseline_hash,
        total_hours_before=total_hours,
        created_at=now,
        updated_at=now,
    )
    session.add(review)
    project = session.get(Project, project_id)
    if project is not None:
        project.stage = PROJECT_STAGE_REVIEW
        project.updated_at = now
        session.add(project)
    session.flush()
    audit_service.record(
        session,
        actor,
        object_type="project_review",
        object_id=review.id,
        action="submitted",
        after={
            "version": version,
            "baseline_id": baseline.id,
            "baseline_hash": baseline_hash,
            "total_hours": total_hours,
            "totals": totals,
            "submit_comment": comment,
        },
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        active = session.exec(
            select(ProjectReview).where(
                ProjectReview.tenant_id == actor.tenant_id,
                ProjectReview.project_id == project_id,
                ProjectReview.status == "submitted",
            )
        ).first()
        if active is not None:
            raise conflict(
                "REVIEW_ALREADY_SUBMITTED",
                f"Review {active.id} is already awaiting decision",
            ) from exc
        raise conflict("REVIEW_SUBMIT_CONFLICT", "Review lock snapshot conflicted; retry") from exc
    session.refresh(review)
    user_names = _resolve_user_names(
        session, actor.tenant_id, {uid for uid in [review.submitted_by] if uid}
    )
    return _review_dict(review, [], questions, user_names=user_names, submit_comment=comment)


def list_reviews(session: Session, actor: Actor, project_id: str) -> list[dict[str, Any]]:
    project_service.require_project_access(session, project_id, actor)
    rows = session.exec(
        select(ProjectReview, Baseline.snapshot["confirmation_questions"])
        .join(Baseline, col(Baseline.id) == col(ProjectReview.baseline_id))
        .where(
            ProjectReview.tenant_id == actor.tenant_id,
            ProjectReview.project_id == project_id,
        )
        .order_by(col(ProjectReview.version).desc())
    ).all()
    reviews = [review for review, _ in rows]
    user_ids = {uid for r in reviews for uid in (r.submitted_by, r.reviewed_by) if uid}
    user_names = _resolve_user_names(session, actor.tenant_id, user_ids)
    decided_ids = {r.id for r in reviews if r.status not in {"submitted", "pending_approval"}}
    submit_comments = _resolve_submit_comments(session, actor.tenant_id, decided_ids)
    return [
        _review_dict(
            review,
            locked_questions=questions,
            user_names=user_names,
            submit_comment=submit_comments.get(review.id),
        )
        for review, questions in rows
    ]


def get_review(session: Session, actor: Actor, project_id: str, review_id: str) -> dict[str, Any]:
    review = _require_review(session, project_id, review_id, actor)
    adjustments = session.exec(
        select(ProjectReviewAdjustment)
        .where(ProjectReviewAdjustment.review_id == review.id)
        .order_by(col(ProjectReviewAdjustment.created_at), col(ProjectReviewAdjustment.id))
    ).all()
    baseline = session.get(Baseline, review.baseline_id)
    user_names = _resolve_user_names(
        session, actor.tenant_id, {uid for uid in (review.submitted_by, review.reviewed_by) if uid}
    )
    submit_comments = _resolve_submit_comments(session, actor.tenant_id, {review.id})
    payload = _review_dict(
        review,
        list(adjustments),
        baseline.snapshot.get("confirmation_questions") if baseline else None,
        user_names=user_names,
        submit_comment=submit_comments.get(review.id),
    )
    payload["approved_snapshot"] = review.approved_snapshot
    if review.status == "approved":
        try:
            snapshot = _verify_approved(review, actor, session)
            _approved_hours(review, snapshot)
        except HTTPException as exc:
            if exc.status_code != 409:
                raise
            payload["approved_snapshot"] = None
            payload["snapshot_diagnostic"] = exc.detail
    return payload


def confirmation_questions(session: Session, actor: Actor, project_id: str) -> list[dict]:
    project_service.require_project_access(session, project_id, actor)
    runs = session.exec(
        select(AgentAssemblyRun)
        .where(
            AgentAssemblyRun.tenant_id == actor.tenant_id, AgentAssemblyRun.project_id == project_id
        )
        .order_by(col(AgentAssemblyRun.created_at), col(AgentAssemblyRun.id))
    ).all()
    return [question for run in runs for question in confirmation.run_questions(run)]


def confirmation_state(session: Session, actor: Actor, project_id: str) -> dict:
    project = project_service.require_project_access(session, project_id, actor)
    latest = project_service.latest_review(session, project)
    if latest and (
        latest.status in {"submitted", "pending_approval"}
        or latest.status == "approved"
        and project.draft_base_version != latest.version
    ):
        baseline = session.get(Baseline, latest.baseline_id)
        snapshot = (
            latest.approved_snapshot
            if latest.status == "approved"
            else baseline.snapshot
            if baseline
            else {}
        )
        questions = (snapshot or {}).get("confirmation_questions")
        evidence = confirmation.evidence_status(questions)
        if evidence != "recorded":
            live = confirmation.gate(confirmation_questions(session, actor, project_id))
            return {
                "questions": [],
                "confirmation_evidence": evidence,
                "recovery_action": "reopen_revision"
                if latest.status == "approved"
                else "reject_for_revision",
                "unresolved_count": None,
                "first_unresolved": None,
                "live_unresolved_count": live["unresolved_count"],
            }
    else:
        questions = confirmation_questions(session, actor, project_id)
    return {
        "questions": questions,
        "confirmation_evidence": "recorded",
        **confirmation.gate(cast(list[dict], questions)),
    }


def open_revision(session: Session, actor: Actor, project_id: str, review_id: str) -> dict:
    _require_review(session, project_id, review_id, actor)
    if not _can_submit_review(actor):
        raise forbidden("REVIEW_SUBMIT_FORBIDDEN", "当前角色不能开启修订")
    project = project_service.lock_project(session, project_id, actor.tenant_id)
    latest = project_service.latest_review(session, project)
    if not latest or latest.id != review_id or latest.status != "approved":
        raise conflict("REVISION_BASE_INVALID", "只能从最近的批准版本开启新修订")
    snapshot = _verify_approved(latest, actor, session)
    # 开修订是修复不完整工时的唯一入口，必须放行；工时问题以诊断返回，导出仍严格拦截。
    hours_diagnostic = approved_hours_diagnostic(latest, snapshot)
    if project.draft_base_version != latest.version:
        for item in _included_items(snapshot):
            row = session.get(ProjectRequirement, item.get("requirement_id"))
            if row and row.project_id == project.id and row.tenant_id == actor.tenant_id:
                row.estimate = deepcopy(item.get("estimate") or {})
                session.add(row)
        project.draft_base_version = latest.version
        project.stage = PROJECT_STAGE_SCOPING
        project.updated_at = datetime.now(UTC)
        session.add(project)
        audit_service.record(
            session,
            actor,
            object_type="project_review",
            object_id=latest.id,
            action="revision_opened",
            after={
                "approved_hash": latest.approved_hash,
                **({"hours_diagnostic": hours_diagnostic} if hours_diagnostic else {}),
            },
        )
        session.commit()
    return {
        "base_review_id": latest.id,
        "revision": latest.version + 1,
        "stage": project.stage,
        "approved_hours_diagnostic": hours_diagnostic,
    }
