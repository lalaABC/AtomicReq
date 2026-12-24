"""管理员兜底：统计租户内其它活跃管理员，保护最后一个管理员不被移除。"""

from __future__ import annotations

from sqlmodel import Session, select

from app.core.actor import ROLE_ADMIN, resolve_user_rbac
from app.core.errors import conflict
from app.models import AppUser


def _user_is_active_admin(session: Session, user: AppUser) -> bool:
    if not user.is_active:
        return False
    roles, _, perms = resolve_user_rbac(session, user)
    return ROLE_ADMIN in roles or "rbac.manage" in perms


def count_other_active_admins(session: Session, tenant_id: str, exclude_user_id: str) -> int:
    active_users = list(
        session.exec(
            select(AppUser).where(
                AppUser.tenant_id == tenant_id,
                AppUser.is_active == True,  # noqa: E712
                AppUser.id != exclude_user_id,
            )
        ).all()
    )
    return sum(1 for u in active_users if _user_is_active_admin(session, u))


def ensure_not_last_admin(
    session: Session,
    tenant_id: str,
    user: AppUser,
    *,
    will_remain_admin: bool,
) -> None:
    """Raise 409 LAST_ADMIN_PROTECTED if this change removes the tenant's last active admin."""
    if will_remain_admin:
        return
    if not _user_is_active_admin(session, user):
        return
    if count_other_active_admins(session, tenant_id, user.id) == 0:
        raise conflict(
            "LAST_ADMIN_PROTECTED",
            "租户内至少保留一名活跃系统管理员，禁止移除最后一个管理员权限或停用最后一个管理员",
        )
