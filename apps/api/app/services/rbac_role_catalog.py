"""角色目录：系统角色种子、角色配置校验、角色输出与生效成员统计、用户生效角色元数据。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import resolve_user_rbac
from app.core.errors import bad_request
from app.models import AppUser, RbacRole, UserRoleBinding
from app.models.base import utcnow
from app.models.rbac import (
    ALL_PERMISSIONS_SET,
    SYSTEM_ROLE_TEMPLATES,
    VALID_DATA_SCOPES,
)


def ensure_system_roles(session: Session, tenant_id: str) -> list[RbacRole]:
    """Idempotently seed the 4 built-in system roles (bd, pm, reviewer, admin) for a tenant."""
    existing_rows = list(
        session.exec(
            select(RbacRole).where(
                RbacRole.tenant_id == tenant_id,
                col(RbacRole.code).in_([str(t["code"]) for t in SYSTEM_ROLE_TEMPLATES]),
            )
        ).all()
    )
    existing_by_code = {row.code: row for row in existing_rows}
    created_any = False
    now = utcnow()
    for tpl in SYSTEM_ROLE_TEMPLATES:
        code = str(tpl["code"])
        if code in existing_by_code:
            continue
        role = RbacRole(
            tenant_id=tenant_id,
            code=code,
            name=str(tpl["name"]),
            description=str(tpl["description"]),
            is_system=True,
            data_scope=str(tpl["data_scope"]),
            permissions=list(tpl["permissions"]),  # type: ignore[arg-type]
            created_at=now,
            updated_at=now,
        )
        session.add(role)
        existing_by_code[code] = role
        created_any = True
    if created_any:
        session.commit()
        for role in existing_by_code.values():
            session.refresh(role)
    return [existing_by_code[str(tpl["code"])] for tpl in SYSTEM_ROLE_TEMPLATES]


def _validate_data_scope(data_scope: str) -> str:
    cleaned = (data_scope or "").strip()
    if cleaned not in VALID_DATA_SCOPES:
        raise bad_request(
            "INVALID_DATA_SCOPE",
            f"数据范围必须为 {', '.join(VALID_DATA_SCOPES)} 之一",
        )
    return cleaned


def _validate_permissions(permissions: list[str]) -> list[str]:
    deduped: list[str] = []
    unknown: list[str] = []
    for raw in permissions:
        perm = str(raw).strip()
        if not perm:
            continue
        if perm not in ALL_PERMISSIONS_SET:
            unknown.append(perm)
            continue
        if perm not in deduped:
            deduped.append(perm)
    if unknown:
        raise bad_request(
            "INVALID_PERMISSIONS",
            f"包含未定义的权限点: {', '.join(sorted(set(unknown)))}",
        )
    return deduped


def _role_dict(
    role: RbacRole,
    *,
    member_count: int = 0,
    members: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": role.id,
        "tenant_id": role.tenant_id,
        "code": role.code,
        "name": role.name,
        "description": role.description,
        "is_system": role.is_system,
        "data_scope": role.data_scope,
        "permissions": list(role.permissions or []),
        "member_count": member_count,
        "created_at": role.created_at.isoformat() if role.created_at else None,
        "updated_at": role.updated_at.isoformat() if role.updated_at else None,
    }
    if members is not None:
        payload["members"] = members
    return payload


def _role_member_index(
    session: Session, tenant_id: str, roles: list[RbacRole]
) -> dict[str, list[dict[str, Any]]]:
    """统计每个角色下的实际生效成员（含显式绑定与旧版主角色回退）。"""
    role_by_id = {role.id: role for role in roles}
    role_by_code = {role.code: role for role in roles}
    users = list(
        session.exec(
            select(AppUser).where(AppUser.tenant_id == tenant_id).order_by(col(AppUser.created_at))
        ).all()
    )
    bindings = list(
        session.exec(select(UserRoleBinding).where(UserRoleBinding.tenant_id == tenant_id)).all()
    )
    bound_role_ids_by_user: dict[str, list[str]] = {}
    for binding in bindings:
        if binding.role_id in role_by_id:
            bound_role_ids_by_user.setdefault(binding.user_id, []).append(binding.role_id)

    members_by_role: dict[str, list[dict[str, Any]]] = {role.id: [] for role in roles}
    for user in users:
        effective_role_ids = list(bound_role_ids_by_user.get(user.id, []))
        primary_role = role_by_code.get(user.role)
        if primary_role is not None and primary_role.id not in effective_role_ids:
            effective_role_ids.append(primary_role.id)
        summary = {
            "id": user.id,
            "display_name": user.display_name,
            "email": user.email,
            "department": user.department,
            "is_active": user.is_active,
        }
        for rid in effective_role_ids:
            members_by_role.setdefault(rid, []).append(summary)
    return members_by_role


def resolve_user_role_metadata(
    session: Session, user: AppUser
) -> tuple[tuple[str, ...], str, frozenset[str], list[str], list[str]]:
    """返回用户生效角色编码、最大数据范围、权限并集、角色 ID 列表与中文名列表。"""
    ensure_system_roles(session, user.tenant_id)
    roles_codes, data_scope, permissions = resolve_user_rbac(session, user)
    if not roles_codes:
        return roles_codes, data_scope, permissions, [], []
    role_rows = list(
        session.exec(
            select(RbacRole).where(
                RbacRole.tenant_id == user.tenant_id,
                col(RbacRole.code).in_(list(roles_codes)),
            )
        ).all()
    )
    by_code = {row.code: row for row in role_rows}
    role_ids = [by_code[code].id for code in roles_codes if code in by_code]
    role_names = [by_code[code].name if code in by_code else code for code in roles_codes]
    return roles_codes, data_scope, permissions, role_ids, role_names
