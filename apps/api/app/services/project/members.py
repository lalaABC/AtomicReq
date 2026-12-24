"""项目成员管理。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import or_
from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import AppUser, ProjectMember
from app.services import audit_service

from .access import require_project_access


def _serialize_member(member: ProjectMember, user: AppUser | None) -> dict[str, Any]:
    return {
        "id": member.id,
        "project_id": member.project_id,
        "user_id": member.user_id,
        "display_name": user.display_name if user else member.user_id,
        "email": user.email if user else None,
        "role": user.role if user else None,
        "department": user.department if user else None,
        "created_at": member.created_at,
    }


def list_project_members(session: Session, actor: Actor, project_id: str) -> dict[str, Any]:
    project = require_project_access(session, project_id, actor)
    members = session.exec(
        select(ProjectMember)
        .where(
            ProjectMember.project_id == project.id,
            ProjectMember.tenant_id == actor.tenant_id,
        )
        .order_by(col(ProjectMember.created_at))
    ).all()
    users = session.exec(
        select(AppUser)
        .where(AppUser.tenant_id == actor.tenant_id)
        .order_by(col(AppUser.display_name), col(AppUser.created_at))
    ).all()
    users_by_id = {user.id: user for user in users}
    member_user_ids = {member.user_id for member in members}

    items = [_serialize_member(member, users_by_id.get(member.user_id)) for member in members]
    candidates = [
        {
            "id": user.id,
            "display_name": user.display_name,
            "email": user.email,
            "role": user.role,
            "department": user.department,
        }
        for user in users
        if user.is_active and user.id not in member_user_ids
    ]
    return {
        "project_id": project.id,
        "owner_id": project.owner_id,
        "items": items,
        "candidates": candidates,
    }


def add_project_member(
    session: Session, actor: Actor, project_id: str, user_id: str
) -> dict[str, Any]:
    project = require_project_access(session, project_id, actor)
    target = session.get(AppUser, user_id)
    if target is None or target.tenant_id != actor.tenant_id or not target.is_active:
        raise bad_request("INVALID_MEMBER_USER", "目标用户不存在、已停用或不属于当前租户")
    existing = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id,
            ProjectMember.user_id == target.id,
            ProjectMember.tenant_id == actor.tenant_id,
        )
    ).first()
    if existing is not None:
        raise conflict("PROJECT_MEMBER_EXISTS", "该用户已是项目成员")

    member = ProjectMember(
        tenant_id=actor.tenant_id,
        project_id=project.id,
        user_id=target.id,
    )
    session.add(member)
    audit_service.record(
        session,
        actor,
        object_type="project",
        object_id=project.id,
        action="member_added",
        after={"user_id": target.id, "display_name": target.display_name},
    )
    session.commit()
    session.refresh(member)
    return _serialize_member(member, target)


def remove_project_member(
    session: Session, actor: Actor, project_id: str, user_id: str
) -> dict[str, Any]:
    project = require_project_access(session, project_id, actor)
    member = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id,
            ProjectMember.tenant_id == actor.tenant_id,
            or_(col(ProjectMember.user_id) == user_id, col(ProjectMember.id) == user_id),
        )
    ).first()
    if member is None:
        raise not_found("project_member", user_id)

    removed_user_id = member.user_id
    session.delete(member)
    audit_service.record(
        session,
        actor,
        object_type="project",
        object_id=project.id,
        action="member_removed",
        before={"user_id": removed_user_id},
    )
    session.commit()
    return {
        "deleted": True,
        "project_id": project.id,
        "user_id": removed_user_id,
    }
