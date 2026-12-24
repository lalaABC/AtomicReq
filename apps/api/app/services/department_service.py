"""租户级部门管理服务：仅管理员可创建、重命名与删除部门，并同步成员与项目归属。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.core.actor import ROLE_ADMIN, Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import AppUser, Department, Project
from app.models.base import utcnow
from app.models.source import ARCHIVED_PROJECT_STAGES
from app.services import audit_service
from app.services.rbac_role_admin import require_rbac_manage


def _clean_name(raw: str | None) -> str:
    return (raw or "").strip()


def _department_dict(
    dept: Department,
    *,
    member_count: int = 0,
    project_count: int = 0,
    members: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": dept.id,
        "tenant_id": dept.tenant_id,
        "name": dept.name,
        "description": dept.description,
        "member_count": member_count,
        "project_count": project_count,
        "created_at": dept.created_at.isoformat() if dept.created_at else None,
        "updated_at": dept.updated_at.isoformat() if dept.updated_at else None,
    }
    if members is not None:
        payload["members"] = members
    return payload


def require_department_exists(
    session: Session, tenant_id: str, department: str | None
) -> str | None:
    """校验传入的非空部门名称已在部门管理中由管理员创建。"""
    cleaned = _clean_name(department)
    if not cleaned:
        return None
    exists = session.exec(
        select(Department.id).where(
            Department.tenant_id == tenant_id,
            Department.name == cleaned,
        )
    ).first()
    if exists is None:
        raise bad_request(
            "DEPARTMENT_NOT_FOUND",
            f"部门「{cleaned}」不存在，请先由管理员在「部门管理」中创建",
        )
    return cleaned


def list_departments(session: Session, actor: Actor) -> list[dict[str, Any]]:
    rows = list(
        session.exec(
            select(Department)
            .where(Department.tenant_id == actor.tenant_id)
            .order_by(col(Department.name).asc(), col(Department.created_at).asc())
        ).all()
    )
    if not rows:
        return []

    include_members = actor.has_role(ROLE_ADMIN) or actor.has_permission("rbac.manage")
    users = list(
        session.exec(
            select(AppUser)
            .where(
                AppUser.tenant_id == actor.tenant_id,
                col(AppUser.department).is_not(None),
            )
            .order_by(col(AppUser.created_at).asc())
        ).all()
    )
    members_by_dept: dict[str, list[dict[str, Any]]] = {}
    for user in users:
        key = _clean_name(user.department)
        if not key:
            continue
        members_by_dept.setdefault(key, []).append(
            {
                "id": user.id,
                "display_name": user.display_name,
                "email": user.email,
                "role": user.role,
                "is_active": user.is_active,
            }
        )

    project_counts: dict[str, int] = {}
    for dept_name, cnt in session.exec(
        select(Project.department, func.count(col(Project.id)))
        .where(
            Project.tenant_id == actor.tenant_id,
            col(Project.department).is_not(None),
            col(Project.stage).notin_(ARCHIVED_PROJECT_STAGES),
        )
        .group_by(Project.department)
    ).all():
        key = _clean_name(dept_name)
        if key:
            project_counts[key] = int(cnt or 0)

    return [
        _department_dict(
            row,
            member_count=len(members_by_dept.get(row.name, [])),
            project_count=project_counts.get(row.name, 0),
            members=members_by_dept.get(row.name, []) if include_members else None,
        )
        for row in rows
    ]


def create_department(
    session: Session,
    actor: Actor,
    *,
    name: str,
    description: str | None = None,
) -> dict[str, Any]:
    require_rbac_manage(actor)
    cleaned_name = _clean_name(name)
    if not cleaned_name:
        raise bad_request("DEPARTMENT_NAME_REQUIRED", "请填写部门名称")
    existing = session.exec(
        select(Department).where(
            Department.tenant_id == actor.tenant_id,
            Department.name == cleaned_name,
        )
    ).first()
    if existing is not None:
        raise conflict("DEPARTMENT_EXISTS", f"部门「{cleaned_name}」已存在")

    now = utcnow()
    dept = Department(
        tenant_id=actor.tenant_id,
        name=cleaned_name,
        description=(description or "").strip() or None,
        created_at=now,
        updated_at=now,
    )
    session.add(dept)
    session.flush()
    audit_service.record(
        session,
        actor,
        object_type="department",
        object_id=dept.id,
        action="created",
        after={"name": dept.name, "description": dept.description},
    )
    session.commit()
    session.refresh(dept)
    return _department_dict(dept, member_count=0, project_count=0, members=[])


def update_department(
    session: Session,
    actor: Actor,
    department_id: str,
    *,
    name: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    require_rbac_manage(actor)
    dept = session.get(Department, department_id)
    if dept is None or dept.tenant_id != actor.tenant_id:
        raise not_found("department", department_id)

    before = {"name": dept.name, "description": dept.description}
    old_name = dept.name

    if name is not None:
        cleaned_name = _clean_name(name)
        if not cleaned_name:
            raise bad_request("DEPARTMENT_NAME_REQUIRED", "部门名称不能为空")
        if cleaned_name != old_name:
            dup = session.exec(
                select(Department).where(
                    Department.tenant_id == actor.tenant_id,
                    Department.name == cleaned_name,
                    Department.id != dept.id,
                )
            ).first()
            if dup is not None:
                raise conflict("DEPARTMENT_EXISTS", f"部门「{cleaned_name}」已存在")
            dept.name = cleaned_name
            # 部门改名时，同步更新该租户下所有成员和项目的部门归属，避免数据断联。
            for user in session.exec(
                select(AppUser).where(
                    AppUser.tenant_id == actor.tenant_id,
                    AppUser.department == old_name,
                )
            ).all():
                user.department = cleaned_name
                session.add(user)
            for project in session.exec(
                select(Project).where(
                    Project.tenant_id == actor.tenant_id,
                    Project.department == old_name,
                )
            ).all():
                project.department = cleaned_name
                session.add(project)

    if description is not None:
        dept.description = description.strip() or None

    dept.updated_at = utcnow()
    session.add(dept)
    audit_service.record(
        session,
        actor,
        object_type="department",
        object_id=dept.id,
        action="updated",
        before=before,
        after={"name": dept.name, "description": dept.description},
    )
    session.commit()
    session.refresh(dept)
    matched = [item for item in list_departments(session, actor) if item["id"] == dept.id]
    return matched[0] if matched else _department_dict(dept)


def delete_department(session: Session, actor: Actor, department_id: str) -> dict[str, Any]:
    require_rbac_manage(actor)
    dept = session.get(Department, department_id)
    if dept is None or dept.tenant_id != actor.tenant_id:
        raise not_found("department", department_id)

    member_count = int(
        session.exec(
            select(func.count(col(AppUser.id))).where(
                AppUser.tenant_id == actor.tenant_id,
                AppUser.department == dept.name,
            )
        ).one()
        or 0
    )
    project_count = int(
        session.exec(
            select(func.count(col(Project.id))).where(
                Project.tenant_id == actor.tenant_id,
                Project.department == dept.name,
                col(Project.stage).notin_(ARCHIVED_PROJECT_STAGES),
            )
        ).one()
        or 0
    )
    if member_count > 0 or project_count > 0:
        parts = []
        if member_count > 0:
            parts.append(f"{member_count} 名成员")
        if project_count > 0:
            parts.append(f"{project_count} 个活跃项目")
        raise conflict(
            "DEPARTMENT_IN_USE",
            f"部门「{dept.name}」下仍有{'和'.join(parts)}，请先调整归属后再删除",
        )

    before = {"name": dept.name, "description": dept.description}
    session.delete(dept)
    audit_service.record(
        session,
        actor,
        object_type="department",
        object_id=dept.id,
        action="deleted",
        before=before,
    )
    session.commit()
    return {"id": dept.id, "name": dept.name, "deleted": True}
