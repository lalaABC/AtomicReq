from fastapi import APIRouter

from app.core.actor import AssetDeleteActorDep, AssetEditActorDep, AssetViewActorDep, SessionDep
from app.schemas.composition import FamilyCreate, FamilyUpdate
from app.services import family_service

router = APIRouter(prefix="/families", tags=["families"])


@router.get("")
def list_families(session: SessionDep, actor: AssetViewActorDep, include_archived: bool = False):
    return family_service.list_families(session, actor.tenant_id, include_archived=include_archived)


@router.post("")
def create_family(payload: FamilyCreate, session: SessionDep, actor: AssetEditActorDep):
    family = family_service.create_family(session, actor, payload)
    return {
        "id": family.id,
        "code": family.code,
        "name": family.name,
        "module_path": family.module_path,
        "description": family.description,
        "status": family.status,
    }


@router.patch("/{family_id}")
def update_family(
    family_id: str, payload: FamilyUpdate, session: SessionDep, actor: AssetEditActorDep
):
    family = family_service.update_family(session, actor, family_id, payload)
    return {
        "id": family.id,
        "code": family.code,
        "name": family.name,
        "module_path": family.module_path,
        "description": family.description,
        "status": family.status,
    }


@router.delete("/{family_id}")
def archive_family(family_id: str, session: SessionDep, actor: AssetDeleteActorDep):
    family = family_service.archive_family(session, actor, family_id)
    return {"id": family.id, "status": family.status}
