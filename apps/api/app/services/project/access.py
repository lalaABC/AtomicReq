"""项目可见性、权限校验与评审锁版检查。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, exists, false, or_
from sqlmodel import Session, col, select

from app.core.actor import ROLE_PM, ROLE_QA, ROLE_REVIEWER, Actor
from app.core.errors import conflict, not_found
from app.models import AuditEvent, Project, ProjectMember, ProjectReview
from app.models.base import utcnow
from app.models.rbac import DATA_SCOPE_ALL, DATA_SCOPE_DEPARTMENT, DATA_SCOPE_OWN

DEPARTMENT_SCOPED_ROLES = {ROLE_PM, ROLE_QA, ROLE_REVIEWER}


def require_project(session: Session, project_id: str, tenant_id: str) -> Project:
    """Tenant-only lookup for internal callers; HTTP routes must use require_project_access."""
    project = session.get(Project, project_id)
    if project is None or project.tenant_id != tenant_id:
        raise not_found("project", project_id)
    return project


def _member_exists(actor: Actor):
    return exists().where(
        col(ProjectMember.project_id) == col(Project.id),
        col(ProjectMember.user_id) == actor.id,
        col(ProjectMember.tenant_id) == actor.tenant_id,
    )


def _creator_match(actor: Actor):
    """Creator survives owner transfer; legacy rows fall back to their created audit."""
    return or_(
        col(Project.created_by) == actor.id,
        and_(
            col(Project.created_by).is_(None),
            exists().where(
                col(AuditEvent.tenant_id) == col(Project.tenant_id),
                col(AuditEvent.object_type) == "project",
                col(AuditEvent.object_id) == col(Project.id),
                col(AuditEvent.action) == "created",
                col(AuditEvent.actor_id) == actor.id,
            ),
        ),
    )


def _visible_conditions(actor: Actor) -> list[Any]:
    """Approved project data scope: all (admin), department (pm/qa/reviewer), own (bd)."""
    scope = actor.effective_data_scope
    if scope == DATA_SCOPE_ALL:
        return []
    if scope == DATA_SCOPE_OWN:
        return [
            or_(
                col(Project.owner_id) == actor.id,
                _creator_match(actor),
                _member_exists(actor),
            )
        ]
    if scope == DATA_SCOPE_DEPARTMENT:
        if actor.department:
            return [Project.department == actor.department]
        return [false()]
    return [false()]


def _audit_creator_matches(session: Session, project: Project, actor: Actor) -> bool:
    if project.created_by is not None:
        return project.created_by == actor.id
    return (
        session.exec(
            select(AuditEvent.id)
            .where(
                AuditEvent.tenant_id == project.tenant_id,
                AuditEvent.object_type == "project",
                AuditEvent.object_id == project.id,
                AuditEvent.action == "created",
                AuditEvent.actor_id == actor.id,
            )
            .limit(1)
        ).first()
        is not None
    )


def _can_access_project(session: Session, project: Project, actor: Actor) -> bool:
    scope = actor.effective_data_scope
    if scope == DATA_SCOPE_ALL:
        return True
    if scope == DATA_SCOPE_OWN:
        if project.owner_id == actor.id:
            return True
        if _audit_creator_matches(session, project, actor):
            return True
        return (
            session.exec(
                select(ProjectMember.id).where(
                    ProjectMember.project_id == project.id,
                    ProjectMember.user_id == actor.id,
                    ProjectMember.tenant_id == actor.tenant_id,
                )
            ).first()
            is not None
        )
    if scope == DATA_SCOPE_DEPARTMENT:
        return bool(actor.department) and project.department == actor.department
    return False


def visible_project_ids_statement(actor: Actor):
    conditions = [Project.tenant_id == actor.tenant_id] + _visible_conditions(actor)
    return select(Project.id).where(*conditions)


def touch_project(session: Session, project_id: str, tenant_id: str) -> None:
    """Any requirement activity updates the single list sorting/display timestamp."""
    project = require_project(session, project_id, tenant_id)
    project.updated_at = utcnow()
    session.add(project)


def require_project_access(session: Session, project_id: str, actor: Actor) -> Project:
    project = require_project(session, project_id, actor.tenant_id)
    if not _can_access_project(session, project, actor):
        # 404 avoids confirming that an invisible project exists.
        raise not_found("project", project_id)
    return project


def lock_project(session: Session, project_id: str, tenant_id: str) -> Project:
    project = session.exec(
        select(Project)
        .where(Project.id == project_id, Project.tenant_id == tenant_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if project is None:
        raise not_found("project", project_id)
    return project


def latest_review(session: Session, project: Project) -> ProjectReview | None:
    return session.exec(
        select(ProjectReview)
        .where(ProjectReview.project_id == project.id, ProjectReview.tenant_id == project.tenant_id)
        .order_by(col(ProjectReview.version).desc())
        .limit(1)
        .execution_options(populate_existing=True)
    ).first()


def ensure_editable(session: Session, project_id: str | None, tenant_id: str) -> None:
    if project_id is None:
        return
    project = lock_project(session, project_id, tenant_id)
    review = latest_review(session, project)
    if review and (
        review.status in {"submitted", "pending_approval"}
        or (review.status == "approved" and project.draft_base_version != review.version)
    ):
        raise conflict(
            "PROJECT_REVIEW_LOCKED",
            "当前修订已锁定",
        )
