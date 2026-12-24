from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import SessionDep
from app.core.actor import ActorDep
from app.services import department_service, rbac_role_admin, rbac_user_roles
from app.services.rbac_role_admin import permission_catalog, reset_system_role

router = APIRouter(prefix="/rbac", tags=["rbac"])


class RbacRoleCreate(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    data_scope: str = Field(default="own")
    permissions: list[str] = Field(default_factory=list)


class RbacRoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    data_scope: str | None = None
    permissions: list[str] | None = None


class UserRolesUpdate(BaseModel):
    role_ids: list[str] = Field(default_factory=list)
    role_codes: list[str] = Field(default_factory=list)


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=500)


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=500)


@router.get("/permissions")
def list_permissions():
    """Return the 6 business domains and 22 atomic RBAC permission points."""
    return permission_catalog()


@router.get("/roles")
def list_roles(session: SessionDep, actor: ActorDep):
    """List tenant roles, auto-seeding the 4 built-in system roles."""
    return rbac_role_admin.list_roles(session, actor)


@router.post("/roles")
def create_role(payload: RbacRoleCreate, session: SessionDep, actor: ActorDep):
    return rbac_role_admin.create_role(session, actor, payload)


@router.patch("/roles/{role_id}")
def update_role(role_id: str, payload: RbacRoleUpdate, session: SessionDep, actor: ActorDep):
    return rbac_role_admin.update_role(session, actor, role_id, payload)


@router.post("/roles/{role_id}/reset")
def reset_role(role_id: str, session: SessionDep, actor: ActorDep):
    return reset_system_role(session, actor, role_id)


@router.delete("/roles/{role_id}")
def delete_role(role_id: str, session: SessionDep, actor: ActorDep):
    return rbac_role_admin.delete_role(session, actor, role_id)


@router.get("/users/{user_id}/roles")
def get_user_roles(user_id: str, session: SessionDep, actor: ActorDep):
    return rbac_user_roles.get_user_roles(session, actor, user_id)


@router.put("/users/{user_id}/roles")
def set_user_roles(user_id: str, payload: UserRolesUpdate, session: SessionDep, actor: ActorDep):
    return rbac_user_roles.set_user_roles(
        session,
        actor,
        user_id,
        role_ids=payload.role_ids,
        role_codes=payload.role_codes,
    )


@router.get("/departments")
def list_departments(session: SessionDep, actor: ActorDep):
    """查询本租户部门列表及成员/项目统计。"""
    return department_service.list_departments(session, actor)


@router.post("/departments")
def create_department(payload: DepartmentCreate, session: SessionDep, actor: ActorDep):
    """仅管理员可创建部门。"""
    return department_service.create_department(
        session, actor, name=payload.name, description=payload.description
    )


@router.patch("/departments/{department_id}")
def update_department(
    department_id: str, payload: DepartmentUpdate, session: SessionDep, actor: ActorDep
):
    """仅管理员可修改部门名称与说明（改名同步更新成员与项目归属）。"""
    return department_service.update_department(
        session,
        actor,
        department_id,
        name=payload.name,
        description=payload.description,
    )


@router.delete("/departments/{department_id}")
def delete_department(department_id: str, session: SessionDep, actor: ActorDep):
    """仅管理员可删除无成员且无活跃项目的部门。"""
    return department_service.delete_department(session, actor, department_id)
