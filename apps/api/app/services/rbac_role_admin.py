"""角色管理：权限目录、角色增删改查与恢复系统默认配置。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import ROLE_ADMIN, Actor
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.models import RbacRole, UserRoleBinding
from app.models.base import utcnow
from app.models.rbac import (
    ALL_PERMISSIONS,
    DATA_SCOPE_ALL,
    RBAC_PERMISSION_DOMAINS,
    SYSTEM_ROLE_TEMPLATE_MAP,
)
from app.services import audit_service
from app.services.rbac_role_catalog import (
    _role_dict as _role_dict,
)
from app.services.rbac_role_catalog import (
    _role_member_index as _role_member_index,
)
from app.services.rbac_role_catalog import (
    _validate_data_scope as _validate_data_scope,
)
from app.services.rbac_role_catalog import (
    _validate_permissions as _validate_permissions,
)
from app.services.rbac_role_catalog import (
    ensure_system_roles as ensure_system_roles,
)


def require_rbac_manage(actor: Actor) -> None:
    if actor.has_role(ROLE_ADMIN) or actor.has_permission("rbac.manage"):
        return
    raise forbidden(
        "RBAC_MANAGE_FORBIDDEN", "仅系统管理员或具备 rbac.manage 权限的成员可管理角色与权限"
    )


def permission_catalog() -> dict[str, Any]:
    return {
        "domains": list(RBAC_PERMISSION_DOMAINS),
        "total_domains": len(RBAC_PERMISSION_DOMAINS),
        "total_permissions": len(ALL_PERMISSIONS),
        "all_permissions": list(ALL_PERMISSIONS),
    }


def list_roles(session: Session, actor: Actor) -> list[dict[str, Any]]:
    ensure_system_roles(session, actor.tenant_id)
    rows = list(
        session.exec(
            select(RbacRole)
            .where(RbacRole.tenant_id == actor.tenant_id)
            .order_by(col(RbacRole.is_system).desc(), col(RbacRole.created_at), col(RbacRole.code))
        ).all()
    )
    members_by_role = _role_member_index(session, actor.tenant_id, rows)
    include_members = actor.has_role(ROLE_ADMIN) or actor.has_permission("rbac.manage")
    return [
        _role_dict(
            row,
            member_count=len(members_by_role.get(row.id, [])),
            members=members_by_role.get(row.id, []) if include_members else None,
        )
        for row in rows
    ]


def create_role(session: Session, actor: Actor, payload) -> dict[str, Any]:
    require_rbac_manage(actor)
    ensure_system_roles(session, actor.tenant_id)
    code = payload.code.strip().lower()
    if not code or not all(ch.isalnum() or ch in "-_" for ch in code):
        raise bad_request("INVALID_ROLE_CODE", "角色标识仅支持字母、数字、连字符与下划线")
    existing = session.exec(
        select(RbacRole).where(
            RbacRole.tenant_id == actor.tenant_id,
            RbacRole.code == code,
        )
    ).first()
    if existing is not None:
        raise conflict("ROLE_CODE_EXISTS", f"角色标识已存在: {code}")

    data_scope = _validate_data_scope(payload.data_scope)
    permissions = _validate_permissions(payload.permissions)
    now = utcnow()
    role = RbacRole(
        tenant_id=actor.tenant_id,
        code=code,
        name=payload.name.strip(),
        description=(payload.description or "").strip() or None,
        is_system=False,
        data_scope=data_scope,
        permissions=permissions,
        created_at=now,
        updated_at=now,
    )
    session.add(role)
    session.flush()
    audit_service.record(
        session,
        actor,
        object_type="rbac_role",
        object_id=role.id,
        action="created",
        after={
            "code": role.code,
            "name": role.name,
            "data_scope": role.data_scope,
            "permissions": role.permissions,
        },
    )
    session.commit()
    session.refresh(role)
    return _role_dict(role, member_count=0)


def update_role(session: Session, actor: Actor, role_id: str, payload) -> dict[str, Any]:
    require_rbac_manage(actor)
    ensure_system_roles(session, actor.tenant_id)
    role = session.get(RbacRole, role_id)
    if role is None or role.tenant_id != actor.tenant_id:
        raise not_found("rbac_role", role_id)

    before = {
        "name": role.name,
        "description": role.description,
        "data_scope": role.data_scope,
        "permissions": list(role.permissions or []),
    }

    new_scope = (
        _validate_data_scope(payload.data_scope)
        if payload.data_scope is not None
        else role.data_scope
    )
    new_perms = (
        _validate_permissions(payload.permissions)
        if payload.permissions is not None
        else list(role.permissions or [])
    )

    # Built-in admin role cannot lose admin management capability or full scope.
    if role.is_system and role.code == ROLE_ADMIN:
        if "rbac.manage" not in new_perms or new_scope != DATA_SCOPE_ALL:
            raise conflict(
                "LAST_ADMIN_PROTECTED",
                "内置系统管理员角色必须保留 rbac.manage 权限与全公司数据范围",
            )

    if payload.name is not None:
        role.name = payload.name.strip()
    if payload.description is not None:
        role.description = payload.description.strip() or None
    role.data_scope = new_scope
    role.permissions = new_perms
    role.updated_at = utcnow()
    session.add(role)
    audit_service.record(
        session,
        actor,
        object_type="rbac_role",
        object_id=role.id,
        action="updated",
        before=before,
        after={
            "name": role.name,
            "description": role.description,
            "data_scope": role.data_scope,
            "permissions": role.permissions,
        },
    )
    session.commit()
    session.refresh(role)
    members_by_role = _role_member_index(session, actor.tenant_id, [role])
    members = members_by_role.get(role.id, [])
    return _role_dict(role, member_count=len(members), members=members)


def reset_system_role(session: Session, actor: Actor, role_id: str) -> dict[str, Any]:
    """将内置角色恢复为系统推荐默认配置。"""
    require_rbac_manage(actor)
    ensure_system_roles(session, actor.tenant_id)
    role = session.get(RbacRole, role_id)
    if role is None or role.tenant_id != actor.tenant_id:
        raise not_found("rbac_role", role_id)
    tpl = SYSTEM_ROLE_TEMPLATE_MAP.get(role.code)
    if not role.is_system or tpl is None:
        raise bad_request("NOT_SYSTEM_ROLE", "仅系统预置角色支持恢复默认配置")

    before = {
        "name": role.name,
        "description": role.description,
        "data_scope": role.data_scope,
        "permissions": list(role.permissions or []),
    }
    role.name = str(tpl["name"])
    role.description = str(tpl["description"])
    role.data_scope = str(tpl["data_scope"])
    role.permissions = list(tpl["permissions"])  # type: ignore[arg-type]
    role.updated_at = utcnow()
    session.add(role)
    audit_service.record(
        session,
        actor,
        object_type="rbac_role",
        object_id=role.id,
        action="reset_default",
        before=before,
        after={
            "name": role.name,
            "description": role.description,
            "data_scope": role.data_scope,
            "permissions": role.permissions,
        },
    )
    session.commit()
    session.refresh(role)
    members_by_role = _role_member_index(session, actor.tenant_id, [role])
    members = members_by_role.get(role.id, [])
    return _role_dict(role, member_count=len(members), members=members)


def delete_role(session: Session, actor: Actor, role_id: str) -> dict[str, Any]:
    require_rbac_manage(actor)
    ensure_system_roles(session, actor.tenant_id)
    role = session.get(RbacRole, role_id)
    if role is None or role.tenant_id != actor.tenant_id:
        raise not_found("rbac_role", role_id)
    if role.is_system:
        raise conflict("SYSTEM_ROLE_PROTECTED", f"系统内置角色 {role.code} 不允许删除")

    bindings = list(
        session.exec(
            select(UserRoleBinding).where(
                UserRoleBinding.tenant_id == actor.tenant_id,
                UserRoleBinding.role_id == role.id,
            )
        ).all()
    )
    for binding in bindings:
        session.delete(binding)
    session.delete(role)
    audit_service.record(
        session,
        actor,
        object_type="rbac_role",
        object_id=role.id,
        action="deleted",
        before={"code": role.code, "name": role.name},
    )
    session.commit()
    return {"id": role.id, "code": role.code, "deleted": True}
