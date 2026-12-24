from fastapi import APIRouter, HTTPException, Query, status

from app.core.actor import Actor, ActorDep, SessionDep
from app.core.errors import not_found
from app.core.rls_context import bind_tenant
from app.core.security import create_access_token, verify_password
from app.models import AppUser
from app.schemas.auth import (
    LoginRequest,
    PasswordResetResult,
    ResetPasswordRequest,
    TokenResponse,
    UserCreateRequest,
    UserInfo,
    UserUpdateRequest,
)
from app.services import auth_service, department_service
from app.services.rbac_admin_guard import ensure_not_last_admin
from app.services.rbac_role_catalog import resolve_user_role_metadata
from app.services.rbac_user_roles import bind_role_code_if_exists, set_user_roles

router = APIRouter(prefix="/auth", tags=["auth"])


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "INVALID_CREDENTIALS", "message": "租户、账号或密码不正确"},
        headers={"WWW-Authenticate": "Bearer"},
    )


def _require_admin(actor: Actor) -> None:
    if not (actor.has_role("admin") or actor.has_permission("rbac.manage")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ADMIN_REQUIRED", "message": "仅管理员可管理租户用户"},
        )


def _user_info(session, user: AppUser, tenant_code: str) -> UserInfo:
    roles, data_scope, permissions, role_ids, role_names = resolve_user_role_metadata(session, user)
    return UserInfo(
        id=user.id,
        tenant_id=user.tenant_id,
        tenant_code=tenant_code,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        department=user.department,
        is_superuser=user.is_superuser,
        is_active=user.is_active,
        data_scope=data_scope,
        roles=list(roles),
        role_ids=role_ids,
        role_names=role_names,
        permissions=sorted(permissions),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, session: SessionDep):
    tenant = auth_service.find_active_tenant(session, payload.tenant_code)
    if tenant is None:
        raise _unauthorized()
    bind_tenant(session, tenant.id)

    user = auth_service.find_active_user(session, tenant.id, payload.email)
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise _unauthorized()

    auth_service.record_login(session, user)

    token = create_access_token(
        user_id=user.id,
        tenant_id=tenant.id,
        role=user.role,
        hashed_password=user.hashed_password,
    )
    return TokenResponse(
        access_token=token,
        user=_user_info(session, user, tenant.code),
    )


@router.get("/me", response_model=UserInfo)
def me(actor: ActorDep, session: SessionDep):
    user = auth_service.get_user(session, actor.user_id)
    if user is None:
        raise _unauthorized()
    tenant = auth_service.get_tenant(session, user.tenant_id)
    return _user_info(session, user, tenant.code if tenant else "")


@router.get("/users", response_model=list[UserInfo])
def list_users(
    actor: ActorDep,
    session: SessionDep,
    department: str | None = Query(default=None, max_length=128),
    unassigned: bool = False,
):
    _require_admin(actor)
    tenant = auth_service.get_tenant(session, actor.tenant_id)
    rows = auth_service.list_tenant_users(
        session, actor.tenant_id, department=department, unassigned=unassigned
    )
    return [_user_info(session, row, tenant.code if tenant else "") for row in rows]


@router.post("/users", response_model=UserInfo)
def create_user(payload: UserCreateRequest, actor: ActorDep, session: SessionDep):
    _require_admin(actor)
    validated_dept = department_service.require_department_exists(
        session, actor.tenant_id, payload.department
    )
    user = auth_service.create_user(
        session,
        tenant_id=actor.tenant_id,
        email=payload.email.strip().lower(),
        display_name=payload.display_name,
        password=payload.password,
        role=payload.role,
        department=validated_dept,
    )
    if payload.role_ids:
        set_user_roles(session, actor, user.id, role_ids=payload.role_ids)
    else:
        bind_role_code_if_exists(session, actor, user.id, payload.role)
    refreshed = auth_service.get_user(session, user.id) or user
    tenant = auth_service.get_tenant(session, actor.tenant_id)
    return _user_info(session, refreshed, tenant.code if tenant else "")


@router.patch("/users/{user_id}", response_model=UserInfo)
def update_user(
    user_id: str,
    payload: UserUpdateRequest,
    actor: ActorDep,
    session: SessionDep,
):
    _require_admin(actor)
    user = auth_service.get_user(session, user_id)
    if user is None or user.tenant_id != actor.tenant_id:
        raise not_found("app_user", user_id)
    if payload.role is not None or payload.is_active is not None:
        next_active = user.is_active if payload.is_active is None else payload.is_active
        next_role = user.role if payload.role is None else payload.role
        ensure_not_last_admin(
            session,
            actor.tenant_id,
            user,
            will_remain_admin=bool(next_active and next_role == "admin"),
        )
    if payload.display_name is not None:
        user.display_name = payload.display_name
    if payload.role is not None:
        user.role = payload.role
    if payload.department is not None:
        user.department = department_service.require_department_exists(
            session, actor.tenant_id, payload.department
        )
    if payload.is_active is not None:
        user.is_active = payload.is_active
    auth_service.save_user(session, user)
    tenant = auth_service.get_tenant(session, actor.tenant_id)
    return _user_info(session, user, tenant.code if tenant else "")


@router.post("/users/{user_id}/reset-password", response_model=PasswordResetResult)
def reset_user_password(
    user_id: str,
    payload: ResetPasswordRequest,
    actor: ActorDep,
    session: SessionDep,
):
    """管理员重置成员密码。

    重置后该成员已签发的令牌立即失效：令牌携带由 hashed_password 派生的密码指纹
    （pwd claim），重置使哈希变化 → 指纹失配 → 旧令牌 401。纯无状态实现，
    不引入会话表，也不需要数据库迁移。
    """
    _require_admin(actor)
    user = auth_service.get_user(session, user_id)
    if user is None or user.tenant_id != actor.tenant_id:
        raise not_found("app_user", user_id)
    auth_service.reset_password(session, actor, user, payload.new_password)
    return PasswordResetResult(id=user.id, email=user.email, password_reset=True)
