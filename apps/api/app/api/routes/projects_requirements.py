from fastapi import APIRouter, Depends

from app.api.deps import SessionDep
from app.api.routes.projects_access import project_access
from app.core.actor import ActorDep
from app.schemas.atom import ProjectRequirementCreate, ProjectRequirementUpdate
from app.services import ai_estimate_service, project_service

router = APIRouter()


@router.get("/{project_id}/requirements/dependency-preview", dependencies=[Depends(project_access)])
def requirement_dependency_preview(
    project_id: str,
    atom_version_id: str,
    session: SessionDep,
    actor: ActorDep,
):
    return project_service.requirement_dependency_preview(
        session, actor, project_id, atom_version_id
    )


@router.post("/{project_id}/requirements", dependencies=[Depends(project_access)])
def add_requirement(
    project_id: str, payload: ProjectRequirementCreate, session: SessionDep, actor: ActorDep
):
    requirement, auto_added = project_service.add_requirement_bundle(
        session, actor, project_id, payload
    )
    return {
        "id": requirement.id,
        "code": requirement.code,
        "name": requirement.name,
        "atom_version_id": requirement.atom_version_id,
        "origin": requirement.origin,
        "custom_module_path": requirement.custom_module_path,
        "description": requirement.description,
        "variant_config": requirement.variant_config,
        "estimate": requirement.estimate,
        "status": requirement.status,
        "auto_added": requirement.auto_added,
        "auto_added_dependencies": auto_added,
        "capability_template_id": requirement.capability_template_id,
        "capability_template_version_id": requirement.capability_template_version_id,
        "module_id": requirement.module_id,
        "assembly_run_id": requirement.assembly_run_id,
        "assembly_candidate_id": requirement.assembly_candidate_id,
        "process_refs": requirement.process_refs,
        "source": requirement.source,
    }


@router.get("/{project_id}/requirements", dependencies=[Depends(project_access)])
def list_requirements(project_id: str, session: SessionDep, actor: ActorDep):
    return project_service.get_project(session, project_id, actor)["requirements"]


@router.patch("/{project_id}/requirements/{requirement_id}", dependencies=[Depends(project_access)])
def update_requirement(
    project_id: str,
    requirement_id: str,
    payload: ProjectRequirementUpdate,
    session: SessionDep,
    actor: ActorDep,
):
    requirement = project_service.update_requirement(
        session, actor, project_id, requirement_id, payload
    )
    return {
        "id": requirement.id,
        "code": requirement.code,
        "name": requirement.name,
        "origin": requirement.origin,
        "custom_module_path": requirement.custom_module_path,
        "description": requirement.description,
        "terminal": requirement.terminal,
        "acceptance_overrides": requirement.acceptance_overrides,
        "status": requirement.status,
        "estimate": requirement.estimate,
    }


@router.post(
    "/{project_id}/requirements/{requirement_id}/ai-estimate",
    dependencies=[Depends(project_access)],
)
def ai_estimate_requirement(
    project_id: str,
    requirement_id: str,
    session: SessionDep,
    actor: ActorDep,
):
    """库外共创功能的工时由 AI 生成并回填；已有工时再生成需要 estimate.edit。"""
    return ai_estimate_service.estimate_requirement(session, actor, project_id, requirement_id)


@router.delete(
    "/{project_id}/requirements/{requirement_id}",
    dependencies=[Depends(project_access)],
)
def remove_requirement(project_id: str, requirement_id: str, session: SessionDep, actor: ActorDep):
    requirement = project_service.remove_requirement(session, actor, project_id, requirement_id)
    return {"id": requirement.id, "status": requirement.status}
