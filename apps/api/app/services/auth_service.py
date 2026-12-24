"""认证与租户用户管理的数据访问层。

自 routes/auth.py、routes/prototype_preview.py 下沉的 session 读写集中在这里；
路由只做参数校验、权限判断与令牌签发，事务边界保持原样。
"""

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import conflict
from app.core.security import hash_password
from app.models import AppUser, Tenant
from app.models.base import utcnow
from app.services import audit_service


def find_active_tenant(session: Session, tenant_code: str) -> Tenant | None:
    return session.exec(
        select(Tenant).where(Tenant.code == tenant_code.strip(), Tenant.status == "active")
    ).first()


def find_active_user(session: Session, tenant_id: str, email: str) -> AppUser | None:
    return session.exec(
        select(AppUser).where(
            AppUser.tenant_id == tenant_id,
            AppUser.email == email.strip(),
            AppUser.is_active == True,  # noqa: E712
        )
    ).first()


def get_user(session: Session, user_id: str) -> AppUser | None:
    return session.get(AppUser, user_id)


def get_tenant(session: Session, tenant_id: str) -> Tenant | None:
    return session.get(Tenant, tenant_id)


def list_tenant_users(
    session: Session,
    tenant_id: str,
    *,
    department: str | None = None,
    unassigned: bool = False,
) -> list[AppUser]:
    statement = select(AppUser).where(AppUser.tenant_id == tenant_id)
    if unassigned:
        statement = statement.where(col(AppUser.department).is_(None))
    elif department:
        statement = statement.where(AppUser.department == department)
    return list(session.exec(statement.order_by(col(AppUser.created_at))).all())


def record_login(session: Session, user: AppUser) -> None:
    """登录成功后落 last_login_at，并在此提交（与原路由同一事务边界）。"""
    user.last_login_at = utcnow()
    session.add(user)
    session.commit()


def create_user(
    session: Session,
    *,
    tenant_id: str,
    email: str,
    display_name: str | None,
    password: str,
    role: str,
    department: str | None,
) -> AppUser:
    if session.exec(
        select(AppUser).where(AppUser.tenant_id == tenant_id, AppUser.email == email)
    ).first():
        raise conflict("USER_EMAIL_EXISTS", f"User email already exists: {email}")
    user = AppUser(
        tenant_id=tenant_id,
        email=email,
        display_name=display_name or email.split("@")[0],
        hashed_password=hash_password(password),
        role=role,
        department=(department or "").strip() or None,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def save_user(session: Session, user: AppUser) -> None:
    """成员信息变更的提交边界：add + commit + refresh，与原路由一致。"""
    session.add(user)
    session.commit()
    session.refresh(user)


def reset_password(session: Session, actor: Actor, user: AppUser, new_password: str) -> None:
    """管理员重置密码：改哈希、记审计、一次提交（旧令牌因 pwd 指纹失配立即失效）。"""
    user.hashed_password = hash_password(new_password)
    session.add(user)
    audit_service.record(
        session,
        actor,
        object_type="app_user",
        object_id=user.id,
        action="password_reset",
        after={"user_id": user.id, "email": user.email},
    )
    session.commit()
