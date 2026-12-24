"""成员角色绑定：查询成员角色、重设成员角色、按角色码补绑定。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import (
    ROLE_ADMIN,
    ROLE_BD,
    ROLE_PM,
    ROLE_QA,
    ROLE_REVIEWER,
    Actor,
    resolve_user_rbac,
)
from app.core.errors import bad_request, not_found
from app.models import AppUser, RbacRole, UserRoleBinding
from app.models.base import utcnow
from app.services import audit_service
from app.services.rbac_admin_guard import (
    ensure_not_last_admin as ensure_not_last_admin,
)
from app.services.rbac_role_admin import (
    require_rbac_manage as require_rbac_manage,
)
from app.services.rbac_role_catalog import (
    _role_dict as _role_dict,
)
from app.services.rbac_role_catalog import (
    ensure_system_roles as ensure_system_roles,
)
from app.services.rbac_role_lookup import (
    _resolve_roles_by_codes as _resolve_roles_by_codes,
)
from app.services.rbac_role_lookup import (
    _resolve_roles_by_ids as _resolve_roles_by_ids,
)

PRIMARY_ROLE_PRIORITY: tuple[str, ...] = (
    ROLE_ADMIN,
    ROLE_REVIEWER,
    ROLE_PM,
    ROLE_BD,
    ROLE_QA,
)


def _pick_primary_role(roles: list[RbacRole]) -> str:
    codes = [r.code for r in roles]
    for candidate in PRIMARY_ROLE_PRIORITY:
        if candidate in codes:
            return candidate
    return codes[0]


def get_user_roles(session: Session, actor: Actor, user_id: str) -> dict[str, Any]:
    if actor.user_id != user_id:
        require_rbac_manage(actor)
    ensure_system_roles(session, actor.tenant_id)
    user = session.get(AppUser, user_id)
    if user is None or user.tenant_id != actor.tenant_id:
        raise not_found("app_user", user_id)

    bound_roles = list(
        session.exec(
            select(RbacRole)
            .join(UserRoleBinding, col(UserRoleBinding.role_id) == col(RbacRole.id))
            .where(
                UserRoleBinding.user_id == user.id,
                UserRoleBinding.tenant_id == actor.tenant_id,
                RbacRole.tenant_id == actor.tenant_id,
            )
            .order_by(col(RbacRole.is_system).desc(), col(RbacRole.created_at).asc())
        ).all()
    )
    # Include primary role in display list if user has not been explicitly bound yet.
    if not bound_roles and user.role:
        primary_row = session.exec(
            select(RbacRole).where(
                RbacRole.tenant_id == actor.tenant_id,
                RbacRole.code == user.role,
            )
        ).first()
        if primary_row is not None:
            bound_roles = [primary_row]

    role_codes, effective_scope, effective_perms = resolve_user_rbac(session, user)
    return {
        "user_id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "primary_role": user.role,
        "roles": [_role_dict(r) for r in bound_roles],
        "role_codes": list(role_codes),
        "effective_data_scope": effective_scope,
        "effective_permissions": sorted(effective_perms),
    }


def set_user_roles(
    session: Session,
    actor: Actor,
    user_id: str,
    *,
    role_ids: list[str] | None = None,
    role_codes: list[str] | None = None,
) -> dict[str, Any]:
    require_rbac_manage(actor)
    ensure_system_roles(session, actor.tenant_id)
    user = session.get(AppUser, user_id)
    if user is None or user.tenant_id != actor.tenant_id:
        raise not_found("app_user", user_id)

    ids = [str(rid).strip() for rid in (role_ids or []) if str(rid).strip()]
    codes = [str(code).strip().lower() for code in (role_codes or []) if str(code).strip()]
    if not ids and not codes:
        raise bad_request("USER_ROLES_REQUIRED", "至少需要为成员分配一个角色")

    resolved: dict[str, RbacRole] = {}
    if ids:
        resolved.update(_resolve_roles_by_ids(session, actor.tenant_id, ids))
    if codes:
        resolved.update(_resolve_roles_by_codes(session, actor.tenant_id, codes))

    target_roles = list(resolved.values())
    will_remain_admin = user.is_active and any(
        r.code == ROLE_ADMIN or "rbac.manage" in (r.permissions or []) for r in target_roles
    )
    ensure_not_last_admin(
        session,
        actor.tenant_id,
        user,
        will_remain_admin=will_remain_admin,
    )

    before_codes, before_scope, _ = resolve_user_rbac(session, user)

    existing_bindings = list(
        session.exec(
            select(UserRoleBinding).where(
                UserRoleBinding.tenant_id == actor.tenant_id,
                UserRoleBinding.user_id == user.id,
            )
        ).all()
    )
    for binding in existing_bindings:
        session.delete(binding)
    session.flush()

    now = utcnow()
    for role in target_roles:
        session.add(
            UserRoleBinding(
                tenant_id=actor.tenant_id,
                user_id=user.id,
                role_id=role.id,
                created_at=now,
            )
        )

    user.role = _pick_primary_role(target_roles)
    session.add(user)
    session.flush()

    after_codes, after_scope, _ = resolve_user_rbac(session, user)
    audit_service.record(
        session,
        actor,
        object_type="app_user",
        object_id=user.id,
        action="roles_updated",
        before={"roles": list(before_codes), "data_scope": before_scope},
        after={"roles": list(after_codes), "data_scope": after_scope, "primary_role": user.role},
    )
    session.commit()
    return get_user_roles(session, actor, user.id)


def bind_role_code_if_exists(session: Session, actor: Actor, user_id: str, role_code: str) -> None:
    """新建成员未显式传 role_ids 时，若主角色码对应正式 RbacRole 则自动建绑定（兼容历史 qa）。"""
    ensure_system_roles(session, actor.tenant_id)
    cleaned = (role_code or "").strip().lower()
    if not cleaned:
        return
    role = session.exec(
        select(RbacRole).where(
            RbacRole.tenant_id == actor.tenant_id,
            RbacRole.code == cleaned,
        )
    ).first()
    if role is not None:
        set_user_roles(session, actor, user_id, role_ids=[role.id])
