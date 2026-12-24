from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import SessionDep
from app.api.routes import (
    projects_configs,
    projects_documents,
    projects_exports,
    projects_flows,
    projects_requirements,
    projects_reviews,
    projects_verification,
)
from app.api.routes.projects_access import project_access
from app.core.actor import ActorDep, ProjectCreateActorDep
from app.schemas.atom import (
    ProjectCreate,
    ProjectCreateFromSolution,
    ProjectUpdate,
)
from app.services import (
    project_service,
)
from app.services.asset_hierarchy_service_solutions import list_industry_solutions

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("/startup-solutions")
def list_startup_solutions(session: SessionDep, actor: ProjectCreateActorDep):
    """售前起盘专用行业方案轻量列表：仅暴露起盘所需基础信息，不开放标准资产库管理权限。"""
    rows = list_industry_solutions(session, actor.tenant_id, status_filter="active")
    return [
        {
            "id": row["id"],
            "code": row["code"],
            "name": row["name"],
            "industry_name": row.get("industry_name"),
            "description": row.get("description"),
            "endpoints": row.get("endpoints") or [],
            "tech_stack": row.get("tech_stack") or [],
            "status": row.get("status") or "active",
            "module_count": row.get("module_count", 0),
            "feature_count": row.get("feature_count", 0),
        }
        for row in rows
    ]


@router.post("")
def create_project(payload: ProjectCreate, session: SessionDep, actor: ProjectCreateActorDep):
    project = project_service.create_project(session, actor, payload)
    return {
        "id": project.id,
        "code": project.code,
        "name": project.name,
        "stage": project.stage,
        "status": project.status,
        "department": project.department,
        "created_by": project.created_by,
        "updated_at": project.updated_at,
    }


@router.post("/from-solution")
def create_project_from_solution(
    payload: ProjectCreateFromSolution, session: SessionDep, actor: ProjectCreateActorDep
):
    return project_service.create_project_from_solution(session, actor, payload)


@router.get("")
def list_projects(
    session: SessionDep,
    actor: ActorDep,
    q: str | None = Query(default=None, max_length=200),
    stage: str | None = Query(default=None, max_length=32),
    department: str | None = Query(default=None, max_length=128),
    unassigned: bool = False,
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    include_archived: bool = False,
):
    total, items, counts = project_service.list_project_summaries(
        session,
        actor=actor,
        q=q.strip() if q else None,
        stage=stage,
        department=department,
        unassigned=unassigned,
        limit=limit,
        offset=offset,
        include_archived=include_archived,
    )
    return {
        "total": total,
        "items": items,
        "counts": counts,
        "limit": limit,
        "offset": offset,
    }


@router.patch("/{project_id}", dependencies=[Depends(project_access)])
def update_project(project_id: str, payload: ProjectUpdate, session: SessionDep, actor: ActorDep):
    from app.services.project.attributes import serialize_updated_project

    project = project_service.update_project(session, actor, project_id, payload)
    return serialize_updated_project(project)


class ProjectMemberCreate(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)


@router.get("/{project_id}/members", dependencies=[Depends(project_access)])
def list_project_members(project_id: str, session: SessionDep, actor: ActorDep):
    return project_service.list_project_members(session, actor, project_id)


@router.post("/{project_id}/members", dependencies=[Depends(project_access)])
def add_project_member(
    project_id: str, payload: ProjectMemberCreate, session: SessionDep, actor: ActorDep
):
    return project_service.add_project_member(session, actor, project_id, payload.user_id)


@router.delete("/{project_id}/members/{user_id}", dependencies=[Depends(project_access)])
def remove_project_member(project_id: str, user_id: str, session: SessionDep, actor: ActorDep):
    return project_service.remove_project_member(session, actor, project_id, user_id)


router.include_router(projects_exports.router)


@router.get("/{project_id}", dependencies=[Depends(project_access)])
def get_project(project_id: str, session: SessionDep, actor: ActorDep):
    return project_service.get_project(session, project_id, actor)


router.include_router(projects_requirements.router)
router.include_router(projects_reviews.router)
router.include_router(projects_verification.router)
router.include_router(projects_documents.router)
router.include_router(projects_configs.router)
router.include_router(projects_flows.router)
