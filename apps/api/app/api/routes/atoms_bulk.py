from fastapi import APIRouter

from app.api.deps import SessionDep
from app.core.actor import AssetDeleteActorDep, AssetEditActorDep, PublishActorDep
from app.schemas.atom import (
    BulkArchiveRequest,
    BulkFamilyRequest,
    BulkPublishRequest,
    BulkTagsRequest,
)
from app.services import atom_bulk_service

router = APIRouter()


@router.post("/bulk/publish")
def bulk_publish_atoms(
    payload: BulkPublishRequest,
    session: SessionDep,
    actor: PublishActorDep,
):
    return atom_bulk_service.bulk_publish_atoms(session, actor, payload.atom_ids)


@router.post("/bulk/archive")
def bulk_archive_atoms(
    payload: BulkArchiveRequest,
    session: SessionDep,
    actor: AssetDeleteActorDep,
):
    return atom_bulk_service.bulk_archive_atoms(session, actor, payload.atom_ids)


@router.post("/bulk/tags")
def bulk_update_tags(
    payload: BulkTagsRequest,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    return atom_bulk_service.bulk_update_tags(
        session, actor, payload.atom_ids, payload.add, payload.remove
    )


@router.post("/bulk/family")
def bulk_assign_family(
    payload: BulkFamilyRequest,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    return atom_bulk_service.bulk_assign_family(session, actor, payload.atom_ids, payload.family_id)
