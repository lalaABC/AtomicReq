from fastapi import APIRouter, Depends

from app.api.deps import SessionDep
from app.api.routes.projects_access import project_access
from app.core.actor import ActorDep
from app.schemas.process import ProcessConfigUpsert
from app.schemas.rule import RuleConfigUpsert
from app.services import process_service, rule_service_project_settings

router = APIRouter()


@router.put("/{project_id}/rule-configs", dependencies=[Depends(project_access)])
def upsert_project_rule_config(
    project_id: str, payload: RuleConfigUpsert, session: SessionDep, actor: ActorDep
):
    config = rule_service_project_settings.upsert_project_rule_config(
        session, actor.tenant_id, project_id, payload
    )
    return {
        "id": config.id,
        "project_id": config.project_id,
        "rule_id": config.rule_id,
        "rule_version_id": config.rule_version_id,
        "params": config.params,
        "enabled": config.enabled,
        "note": config.note,
    }


@router.get("/{project_id}/rule-configs", dependencies=[Depends(project_access)])
def list_project_rule_configs(project_id: str, session: SessionDep, actor: ActorDep):
    return rule_service_project_settings.list_project_rule_configs(
        session, actor.tenant_id, project_id
    )


@router.put("/{project_id}/process-configs", dependencies=[Depends(project_access)])
def upsert_project_process_config(
    project_id: str, payload: ProcessConfigUpsert, session: SessionDep, actor: ActorDep
):
    config = process_service.upsert_project_process_config(
        session, actor.tenant_id, project_id, payload
    )
    return {
        "id": config.id,
        "project_id": config.project_id,
        "process_id": config.process_id,
        "process_version_id": config.process_version_id,
        "params": config.params,
        "enabled": config.enabled,
        "note": config.note,
    }


@router.get("/{project_id}/process-configs", dependencies=[Depends(project_access)])
def list_project_process_configs(project_id: str, session: SessionDep, actor: ActorDep):
    return process_service.list_project_process_configs(session, actor.tenant_id, project_id)
