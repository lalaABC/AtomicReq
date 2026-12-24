from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import SessionDep
from app.core.actor import AssetEditActorDep, AssetViewActorDep
from app.schemas.process import ProcessCreate, ProcessUpdate
from app.services import ai_draft_service, process_service
from app.services.process_versioning import _process_dict

router = APIRouter(prefix="/processes", tags=["processes"])


class ProcessAiDraftRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


@router.post("/ai-draft")
def ai_draft_process(payload: ProcessAiDraftRequest, actor: AssetEditActorDep):
    """一句话起草通用业务流程草案：零副作用、不落库，人工确认后再 POST /processes 创建。"""
    _ = actor
    return ai_draft_service.draft_process(payload.prompt)


@router.post("")
def create_process(payload: ProcessCreate, session: SessionDep, actor: AssetEditActorDep):
    process = process_service.create_process(
        session, actor.tenant_id, payload, actor_id=actor.user_id
    )
    return _process_dict(session, process, include_steps=True)


@router.get("")
def list_processes(
    session: SessionDep,
    actor: AssetViewActorDep,
    q: str | None = None,
    module_id: str | None = None,
    status: str | None = None,
    include_archived: bool = False,
):
    return process_service.list_processes(
        session,
        actor.tenant_id,
        q=q,
        module_id=module_id,
        status=status,
        include_archived=include_archived,
    )


@router.get("/for-module/{module_id}")
def processes_for_module(module_id: str, session: SessionDep, actor: AssetViewActorDep):
    return process_service.processes_for_module(session, actor.tenant_id, module_id)


@router.get("/{process_id}")
def get_process(process_id: str, session: SessionDep, actor: AssetViewActorDep):
    process = process_service.get_process(session, actor.tenant_id, process_id)
    return _process_dict(session, process, include_steps=True)


@router.patch("/{process_id}")
def update_process(
    process_id: str,
    payload: ProcessUpdate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    process = process_service.update_process(
        session, actor.tenant_id, process_id, payload, actor_id=actor.user_id
    )
    return _process_dict(session, process, include_steps=True)
