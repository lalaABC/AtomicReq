from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlmodel import Session, col, select

from app.core.config import settings
from app.core.db import engine, get_session
from app.core.rls_context import bind_tenant, current_tenant_id
from app.core.security import PASSWORD_FINGERPRINT_CLAIM, decode_token, password_fingerprint
from app.models import AppUser, RbacRole, Tenant, UserRoleBinding
from app.models.rbac import (
    ALL_PERMISSIONS,
    DATA_SCOPE_ALL,
    DATA_SCOPE_OWN,
    LEGACY_ROLE_FALLBACKS,
    SYSTEM_ROLE_TEMPLATE_MAP,
    max_data_scope,
)

ROLE_BD = "bd"
ROLE_PM = "pm"
ROLE_QA = "qa"
ROLE_REVIEWER = "reviewer"
ROLE_ADMIN = "admin"
VALID_ROLES = {ROLE_BD, ROLE_PM, ROLE_QA, ROLE_REVIEWER, ROLE_ADMIN}

SessionDep = Annotated[Session, Depends(get_session)]
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/auth/login", auto_error=False)


def default_role_profile(role_code: str) -> tuple[str, frozenset[str]]:
    """Fallback (data_scope, permissions) for built-in or legacy role codes."""
    tpl = SYSTEM_ROLE_TEMPLATE_MAP.get(role_code) or LEGACY_ROLE_FALLBACKS.get(role_code)
    if tpl is not None:
        return (
            str(tpl["data_scope"]),
            frozenset(str(p) for p in tpl["permissions"]),  # type: ignore[union-attr]
        )
    return DATA_SCOPE_OWN, frozenset()


def resolve_user_rbac(
    session: Session, user: AppUser
) -> tuple[tuple[str, ...], str, frozenset[str]]:
    """Merge AppUser.role and UserRoleBinding rows into (roles, max_scope, union_perms)."""
    bound_roles = list(
        session.exec(
            select(RbacRole)
            .join(UserRoleBinding, col(UserRoleBinding.role_id) == col(RbacRole.id))
            .where(
                UserRoleBinding.user_id == user.id,
                UserRoleBinding.tenant_id == user.tenant_id,
                RbacRole.tenant_id == user.tenant_id,
            )
            .order_by(col(RbacRole.is_system).desc(), col(RbacRole.created_at).asc())
        ).all()
    )

    role_codes: list[str] = []
    scopes: list[str] = []
    perms: set[str] = set()

    for role in bound_roles:
        if role.code not in role_codes:
            role_codes.append(role.code)
        scopes.append(role.data_scope)
        perms.update(str(p) for p in (role.permissions or []))

    # Merge primary AppUser.role for backward compatibility with single-role users.
    if user.role and user.role not in role_codes:
        role_codes.insert(0, user.role)
        db_primary = session.exec(
            select(RbacRole).where(
                RbacRole.tenant_id == user.tenant_id,
                RbacRole.code == user.role,
            )
        ).first()
        if db_primary is not None:
            scopes.append(db_primary.data_scope)
            perms.update(str(p) for p in (db_primary.permissions or []))
        else:
            fallback_scope, fallback_perms = default_role_profile(user.role)
            scopes.append(fallback_scope)
            perms.update(fallback_perms)

    if not role_codes and user.role:
        role_codes = [user.role]

    return tuple(role_codes), max_data_scope(scopes), frozenset(perms)


@dataclass(frozen=True)
class Actor:
    user_id: str
    tenant_id: str
    role: str
    name: str = ""
    email: str = ""
    department: str | None = None
    roles: tuple[str, ...] = ()
    data_scope: str = DATA_SCOPE_OWN
    permissions: frozenset[str] = frozenset()

    @property
    def id(self) -> str:
        return self.user_id

    @property
    def effective_roles(self) -> tuple[str, ...]:
        if self.roles:
            return self.roles
        return (self.role,) if self.role else ()

    @property
    def effective_data_scope(self) -> str:
        if self.roles:
            return self.data_scope
        fallback_scope, _ = default_role_profile(self.role)
        return max_data_scope([self.data_scope, fallback_scope])

    @property
    def effective_permissions(self) -> frozenset[str]:
        if self.permissions or self.roles:
            return self.permissions
        _, fallback_perms = default_role_profile(self.role)
        return fallback_perms

    def has_role(self, role_code: str) -> bool:
        return role_code == self.role or role_code in self.effective_roles

    def has_permission(self, permission: str) -> bool:
        return permission in self.effective_permissions

    @property
    def can_publish(self) -> bool:
        return self.has_permission("asset.publish")


def _unauthorized(message: str = "Could not validate credentials") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "UNAUTHORIZED", "message": message},
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_actor(
    session: SessionDep,
    token: Annotated[str | None, Depends(oauth2_scheme)] = None,
) -> Actor:
    if token:
        try:
            payload = decode_token(token)
        except jwt.InvalidTokenError as exc:
            raise _unauthorized() from exc
        user_id = payload.get("sub")
        if not isinstance(user_id, str):
            raise _unauthorized()
        user = session.get(AppUser, user_id)
        if user is None or not user.is_active:
            raise _unauthorized()
        fingerprint = payload.get(PASSWORD_FINGERPRINT_CLAIM)
        if isinstance(fingerprint, str) and fingerprint:
            # 指纹失配 = 该成员的密码已被重置 → 旧令牌立即失效（纯无状态，无数据库迁移）。
            # 向后兼容：本改动之前签发的令牌不含该 claim，一律放行。
            if fingerprint != password_fingerprint(user.hashed_password):
                raise _unauthorized("Password has been reset, please sign in again")
        roles, data_scope, permissions = resolve_user_rbac(session, user)
        return Actor(
            user_id=user.id,
            tenant_id=user.tenant_id,
            role=user.role,
            name=user.display_name,
            email=user.email,
            department=user.department,
            roles=roles,
            data_scope=data_scope,
            permissions=permissions,
        )

    if settings.AUTH_MODE == "dev":
        tenant = session.exec(
            select(Tenant).where(Tenant.code == settings.DEFAULT_TENANT_CODE)
        ).first()
        if tenant is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"code": "TENANT_NOT_READY", "message": "Default tenant is not seeded"},
            )
        bind_tenant(session, tenant.id)
        return Actor(
            user_id="dev-admin",
            tenant_id=tenant.id,
            role=ROLE_ADMIN,
            name="Dev Admin",
            email="dev@local",
            roles=(ROLE_ADMIN,),
            data_scope=DATA_SCOPE_ALL,
            permissions=frozenset(ALL_PERMISSIONS),
        )

    raise _unauthorized("Missing bearer token")


ActorDep = Annotated[Actor, Depends(get_actor)]


def get_actor_short(
    token: Annotated[str | None, Depends(oauth2_scheme)] = None,
) -> Actor:
    """流式接口专用鉴权：独立短事务查完即释放连接，不在 SSE 期间持有 idle in transaction 锁。"""
    with Session(engine) as session:
        actor = get_actor(session, token)
    current_tenant_id.set(actor.tenant_id)
    return actor


ShortSessionActorDep = Annotated[Actor, Depends(get_actor_short)]


def require_publish(actor: ActorDep) -> Actor:
    if not actor.can_publish:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "PUBLISH_FORBIDDEN",
                "message": "仅具备发布标准资产权限的成员可执行此操作",
            },
        )
    return actor


PublishActorDep = Annotated[Actor, Depends(require_publish)]


def require_permission(permission: str, message: str | None = None):
    """FastAPI 依赖工厂：校验调用者具备指定 RBAC 权限点。"""
    err_message = message or f"当前账号缺少所需权限：{permission}"

    def _dependency(actor: ActorDep) -> Actor:
        if not actor.has_permission(permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "PERMISSION_DENIED", "message": err_message},
            )
        return actor

    return _dependency


AssetViewActorDep = Annotated[
    Actor,
    Depends(require_permission("asset.view", "当前账号无权查看标准资产库")),
]
AssetEditActorDep = Annotated[
    Actor,
    Depends(require_permission("asset.edit", "当前账号无权维护标准资产库")),
]
AssetDeleteActorDep = Annotated[
    Actor,
    Depends(require_permission("asset.delete", "当前账号无权归档或删除标准资产")),
]
PromotionReviewActorDep = Annotated[
    Actor,
    Depends(require_permission("promotion.review", "当前账号无权查看或处理入库待审")),
]
PromotionApproveActorDep = Annotated[
    Actor,
    Depends(require_permission("promotion.approve", "当前账号无权批准或驳回资产入库")),
]
ProjectCreateActorDep = Annotated[
    Actor,
    Depends(require_permission("project.create", "当前账号无权新建项目")),
]
ScopeEditActorDep = Annotated[
    Actor,
    Depends(require_permission("scope.edit", "当前账号无权编辑项目方案清单")),
]
