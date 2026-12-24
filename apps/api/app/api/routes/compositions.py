from fastapi import APIRouter

from app.core.actor import (
    AssetDeleteActorDep,
    AssetEditActorDep,
    AssetViewActorDep,
    ProjectCreateActorDep,
    SessionDep,
)
from app.schemas.composition import (
    CompositionItemCreate,
    CompositionTemplateCreate,
    CompositionTemplateUpdate,
    InstantiateTemplateRequest,
)
from app.services import (
    composition_instantiate,
    composition_item,
    composition_read,
    composition_template,
)

router = APIRouter(tags=["compositions"])


@router.get("/composition-templates")
def list_templates(session: SessionDep, actor: AssetViewActorDep):
    return composition_read.list_templates(session, actor.tenant_id)


@router.post("/composition-templates")
def create_template(
    payload: CompositionTemplateCreate, session: SessionDep, actor: AssetEditActorDep
):
    template = composition_template.create_template(session, actor, payload)
    return composition_read.get_template(session, template.id, actor.tenant_id)


@router.get("/composition-templates/{template_id}")
def get_template(template_id: str, session: SessionDep, actor: AssetViewActorDep):
    return composition_read.get_template(session, template_id, actor.tenant_id)


@router.patch("/composition-templates/{template_id}")
def update_template(
    template_id: str,
    payload: CompositionTemplateUpdate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    template = composition_template.update_template(session, actor, template_id, payload)
    return {
        "id": template.id,
        "code": template.code,
        "name": template.name,
        "version": template.version,
        "status": template.status,
    }


@router.delete("/composition-templates/{template_id}")
def archive_template(template_id: str, session: SessionDep, actor: AssetDeleteActorDep):
    template = composition_template.archive_template(session, actor, template_id)
    return {"id": template.id, "status": template.status}


@router.post("/composition-templates/{template_id}/items")
def add_item(
    template_id: str,
    payload: CompositionItemCreate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    item = composition_item.add_item(session, actor, template_id, payload)
    return {"id": item.id, "group_key": item.group_key, "group_type": item.group_type}


@router.delete("/composition-items/{item_id}")
def remove_item(item_id: str, session: SessionDep, actor: AssetDeleteActorDep):
    composition_item.remove_item(session, actor, item_id)
    return {"id": item_id, "status": "deleted"}


@router.post("/composition-templates/{template_id}/instantiate")
def instantiate_template(
    template_id: str,
    payload: InstantiateTemplateRequest,
    session: SessionDep,
    actor: ProjectCreateActorDep,
):
    return composition_instantiate.instantiate_template(session, actor, template_id, payload)
