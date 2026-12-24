from fastapi import APIRouter, Depends

from app.api.deps import SessionDep
from app.api.routes.projects_access import project_access
from app.core.actor import ActorDep
from app.schemas.project_flow import ProjectFlowCreate, ProjectFlowUpdate
from app.services import project_flow_service

router = APIRouter()


@router.get("/{project_id}/flows", dependencies=[Depends(project_access)])
def list_project_flows(project_id: str, session: SessionDep, actor: ActorDep):
    return project_flow_service.list_flows(session, actor, project_id)


@router.post("/{project_id}/flows", dependencies=[Depends(project_access)])
def create_project_flow(
    project_id: str, payload: ProjectFlowCreate, session: SessionDep, actor: ActorDep
):
    return project_flow_service.create_manual_flow(session, actor, project_id, payload)


@router.patch("/{project_id}/flows/{flow_id}", dependencies=[Depends(project_access)])
def update_project_flow(
    project_id: str,
    flow_id: str,
    payload: ProjectFlowUpdate,
    session: SessionDep,
    actor: ActorDep,
):
    return project_flow_service.update_flow(session, actor, project_id, flow_id, payload)


@router.post("/{project_id}/flows/{flow_id}/confirm", dependencies=[Depends(project_access)])
def confirm_project_flow(project_id: str, flow_id: str, session: SessionDep, actor: ActorDep):
    return project_flow_service.confirm_flow(session, actor, project_id, flow_id)


@router.delete("/{project_id}/flows/{flow_id}", dependencies=[Depends(project_access)])
def delete_project_flow(project_id: str, flow_id: str, session: SessionDep, actor: ActorDep):
    return project_flow_service.delete_flow(session, actor, project_id, flow_id)
