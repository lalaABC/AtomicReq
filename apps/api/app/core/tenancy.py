from sqlmodel import Session, col, select

from app.core.config import settings
from app.core.rls_context import bind_tenant
from app.core.security import hash_password, verify_password
from app.models import AppUser, Tenant

DEMO_LOGIN = "admin"


def ensure_default_tenant(session: Session) -> Tenant:
    tenant = session.exec(select(Tenant).where(Tenant.code == settings.DEFAULT_TENANT_CODE)).first()
    if tenant is not None:
        return tenant
    tenant = Tenant(
        code=settings.DEFAULT_TENANT_CODE,
        name=settings.DEFAULT_TENANT_NAME,
        status="active",
    )
    session.add(tenant)
    session.flush()
    return tenant


def _find_demo_admin(session: Session, tenant: Tenant) -> AppUser | None:
    # 旧库里可能还留着用历史邮箱登录的演示管理员，按需从配置里补一个登录名一起找。
    demo_logins = [DEMO_LOGIN]
    if settings.LEGACY_DEMO_LOGIN:
        demo_logins.append(settings.LEGACY_DEMO_LOGIN)
    users = session.exec(
        select(AppUser)
        .where(AppUser.tenant_id == tenant.id, col(AppUser.email).in_(demo_logins))
        .with_for_update()
    ).all()
    if not users:
        if session.exec(select(AppUser.id).where(AppUser.tenant_id == tenant.id)).first():
            raise ValueError("租户已有用户，请先确认原演示管理员身份")
        return None
    if len(users) != 1:
        raise ValueError("演示管理员新旧登录名同时存在，请先处理账号冲突")
    user = users[0]
    if not (user.is_superuser and user.role == "admin" and user.is_active):
        raise ValueError("演示管理员登录名已由其他身份使用")
    return user


def ensure_admin_user(session: Session, tenant: Tenant) -> AppUser:
    local_demo = (
        settings.LOCAL_DEMO_ADMIN and settings.ENVIRONMENT == "local" and tenant.code == "default"
    )
    if local_demo:
        email = password = DEMO_LOGIN
        user = _find_demo_admin(session, tenant)
    else:
        email = settings.FIRST_SUPERUSER
        password = settings.FIRST_SUPERUSER_PASSWORD
        user = session.exec(
            select(AppUser).where(AppUser.tenant_id == tenant.id, AppUser.email == email)
        ).first()
    if user is not None:
        if settings.ENVIRONMENT in {"local", "test"} and not verify_password(
            password, user.hashed_password
        ):
            if local_demo and user.email == DEMO_LOGIN:
                raise ValueError("演示管理员目标账号已设置其他密码，请先确认身份")
            user.hashed_password = hash_password(password)
        user.email = email
        return user

    user = AppUser(
        tenant_id=tenant.id,
        email=email,
        display_name="系统管理员",
        hashed_password=hash_password(password),
        role="admin",
        is_superuser=True,
    )
    session.add(user)
    session.flush()
    return user


def init_db(session: Session) -> None:
    tenant = ensure_default_tenant(session)
    bind_tenant(session, tenant.id)
    ensure_admin_user(session, tenant)
    session.commit()
