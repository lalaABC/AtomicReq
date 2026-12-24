from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.core.actor import AssetDeleteActorDep, AssetEditActorDep, AssetViewActorDep
from app.schemas.module import ModuleCreate, ModuleUpdate
from app.services import module_service

router = APIRouter(prefix="/modules", tags=["modules"])


@router.get("/tree")
def get_module_tree(
    session: SessionDep,
    actor: AssetViewActorDep,
    include_archived: bool = False,
):
    return module_service.module_tree(session, actor.tenant_id, include_archived=include_archived)


@router.get("")
def list_modules(
    session: SessionDep,
    actor: AssetViewActorDep,
    kind: str | None = Query(default="business_module"),
    navigable_only: bool = True,
    include_archived: bool = False,
):
    return module_service.list_modules(
        session,
        actor.tenant_id,
        kind=kind,
        navigable_only=navigable_only,
        include_archived=include_archived,
    )


@router.post("")
def create_module(payload: ModuleCreate, session: SessionDep, actor: AssetEditActorDep):
    return module_service._module_dict(
        module_service.create_module(session, actor.tenant_id, payload)
    )


@router.get("/{module_id}")
def get_module(module_id: str, session: SessionDep, actor: AssetViewActorDep):
    return module_service._module_dict(
        module_service.get_module(session, actor.tenant_id, module_id)
    )


@router.patch("/{module_id}")
def update_module(
    module_id: str,
    payload: ModuleUpdate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    return module_service._module_dict(
        module_service.update_module(session, actor.tenant_id, module_id, payload)
    )


@router.post("/{module_id}/archive")
def archive_module(module_id: str, session: SessionDep, actor: AssetDeleteActorDep):
    return module_service._module_dict(
        module_service.archive_module(session, actor.tenant_id, module_id)
    )
