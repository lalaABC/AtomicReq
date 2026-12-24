from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.api.routes import atoms_bulk
from app.core.actor import (
    AssetDeleteActorDep,
    AssetEditActorDep,
    AssetViewActorDep,
    PublishActorDep,
)
from app.core.errors import bad_request, conflict
from app.schemas.atom import (
    AtomCreate,
    AtomDetail,
    AtomUpdate,
    AtomVersionCreate,
    AtomVersionUpdate,
    DependencyCreate,
    DerivedVariantCreate,
    PromoteVariantRequest,
    SearchResponse,
    VariantOptionCreate,
    VariantOptionUpdate,
)
from app.services import (
    atom_dependency_service,
    atom_detail_service,
    atom_query_service,
    atom_version_service,
    atom_write_service,
    search_service,
    usage_service,
    variant_service,
)

router = APIRouter(prefix="/atoms", tags=["atoms"])


@router.post("", response_model=AtomDetail)
def create_atom(payload: AtomCreate, session: SessionDep, actor: AssetEditActorDep):
    atom = atom_write_service.create_atom(session, actor, payload)
    if payload.variant and atom.current_version_id:
        variant_service.add_option(
            session,
            actor,
            atom.current_version_id,
            VariantOptionCreate(**payload.variant),
        )
    return atom_detail_service.get_atom_detail(session, atom.id, actor.tenant_id)


@router.get("", response_model=list[dict])
def list_atoms(
    session: SessionDep,
    actor: AssetViewActorDep,
    q: str | None = None,
    status: str | None = None,
    module_path: str | None = None,
    domain: str | None = None,
    family_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    _, rows = atom_query_service.list_atoms(
        session,
        tenant_id=actor.tenant_id,
        q=q,
        status=status,
        module_path=module_path,
        family_id=family_id,
        domain=domain,
        limit=limit,
        offset=offset,
    )
    return [
        {
            "id": atom.id,
            "code": atom.code,
            "name": atom.name,
            "aliases": atom.aliases,
            "module_path": atom.module_path,
            "family_id": atom.family_id,
            "module_id": atom.module_id,
            "domain": atom.domain,
            "status": atom.status,
            "current_version_id": atom.current_version_id,
        }
        for atom in rows
    ]


# Static paths must be declared before /{atom_id}.
@router.get("/search", response_model=SearchResponse)
def search_atoms(
    session: SessionDep,
    actor: AssetViewActorDep,
    q: str = "",
    status: str | None = None,
    module_path: str | None = None,
    domain: str | None = None,
    capability: str | None = None,
    subcapability: str | None = None,
    industry: str | None = None,
    requirement_type: str | None = None,
    family_id: str | None = None,
    module_id: str | None = None,
    capability_template_id: str | None = None,
    object_type: str | None = None,
    terminal: str | None = None,
    role: str | None = None,
    min_quality: float | None = None,
    include_drafts: bool = False,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    total, items, mode = search_service.search(
        session,
        tenant_id=actor.tenant_id,
        q=q,
        status=status,
        module_path=module_path,
        domain=domain,
        capability=capability,
        subcapability=subcapability,
        industry=industry,
        requirement_type=requirement_type,
        family_id=family_id,
        module_id=module_id,
        capability_template_id=capability_template_id,
        object_type=object_type,
        terminal=terminal,
        role=role,
        min_quality=min_quality,
        limit=limit,
        offset=offset,
        include_drafts=include_drafts,
    )
    return {"total": total, "items": items, "query": q, "mode": mode}


@router.get("/similar")
def similar_atoms(
    session: SessionDep,
    actor: AssetViewActorDep,
    atom_id: str | None = None,
    q: str | None = None,
    limit: int = Query(default=5, ge=1, le=20),
):
    return search_service.similar_atoms(
        session, actor.tenant_id, atom_id=atom_id, text=q, limit=limit
    )


@router.get("/{atom_id}/usage")
def atom_usage(atom_id: str, session: SessionDep, actor: AssetViewActorDep):
    return usage_service.atom_usage(session, atom_id, actor.tenant_id)


@router.get("/facets")
def atom_facets(session: SessionDep, actor: AssetViewActorDep, include_drafts: bool = False):
    return search_service.facets(session, actor.tenant_id, include_drafts=include_drafts)


router.include_router(atoms_bulk.router)


@router.get("/variants", response_model=list[dict])
def list_all_variants(session: SessionDep, actor: AssetViewActorDep, atom_id: str | None = None):
    rows = variant_service.list_variants(session, tenant_id=actor.tenant_id, atom_id=atom_id)
    return [_variant_response(row) for row in rows]


@router.patch("/variant-options/{option_id}")
def update_variant_option(
    option_id: str,
    payload: VariantOptionUpdate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    option = variant_service.update_option(session, actor, option_id, payload)
    return _option_response(option)


@router.delete("/variant-options/{option_id}")
def delete_variant_option(option_id: str, session: SessionDep, actor: AssetDeleteActorDep):
    variant_service.delete_option(session, actor, option_id)
    return {"id": option_id, "status": "deleted"}


@router.delete("/dependencies/{dependency_id}")
def delete_dependency(dependency_id: str, session: SessionDep, actor: AssetDeleteActorDep):
    atom_dependency_service.delete_dependency(session, actor, dependency_id)
    return {"id": dependency_id, "status": "deleted"}


@router.post("/variants/{variant_id}/promote")
def promote_variant(
    variant_id: str,
    payload: PromoteVariantRequest,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    version = variant_service.promote(session, actor, variant_id, payload)
    return _version_response(version)


@router.post("/versions/{version_id}/publish")
def publish_version(
    version_id: str,
    session: SessionDep,
    actor: PublishActorDep,
):
    version = atom_version_service.publish_version(session, actor, version_id)
    return _version_response(version)


@router.post("/versions/{version_id}/deprecate")
def deprecate_version(
    version_id: str,
    session: SessionDep,
    actor: PublishActorDep,
):
    version = atom_version_service.deprecate_version(session, actor, version_id)
    return _version_response(version)


@router.patch("/versions/{version_id}")
def update_version(
    version_id: str, payload: AtomVersionUpdate, session: SessionDep, actor: AssetEditActorDep
):
    version = atom_version_service.update_version(session, actor, version_id, payload)
    return _version_response(version)


@router.patch("/{atom_id}")
def update_atom(atom_id: str, payload: AtomUpdate, session: SessionDep, actor: AssetEditActorDep):
    atom = atom_write_service.update_atom_metadata(session, actor, atom_id, payload)
    return atom_detail_service.get_atom_detail(session, atom.id, actor.tenant_id)


@router.delete("/{atom_id}")
def archive_atom(atom_id: str, session: SessionDep, actor: AssetDeleteActorDep):
    atom = atom_write_service.archive_atom(session, actor, atom_id)
    return {"id": atom.id, "status": atom.status}


@router.delete("/versions/{version_id}")
def delete_version(version_id: str, session: SessionDep, actor: AssetDeleteActorDep):
    atom_version_service.delete_version(session, actor, version_id)
    return {"id": version_id, "status": "deleted"}


@router.get("/{atom_id}/compare")
def compare_versions(
    atom_id: str,
    left_version_id: str,
    right_version_id: str,
    session: SessionDep,
    actor: AssetViewActorDep,
):
    return atom_detail_service.compare_versions(
        session, atom_id, left_version_id, right_version_id, actor.tenant_id
    )


@router.get("/{atom_id}", response_model=AtomDetail)
def get_atom(atom_id: str, session: SessionDep, actor: AssetViewActorDep):
    return atom_detail_service.get_atom_detail(session, atom_id, actor.tenant_id)


@router.post("/{atom_id}/dependencies")
def add_dependency(
    atom_id: str, payload: DependencyCreate, session: SessionDep, actor: AssetEditActorDep
):
    dependency = atom_dependency_service.add_dependency(session, actor, atom_id, payload)
    return {
        "id": dependency.id,
        "source_version_id": dependency.source_version_id,
        "target_atom_id": dependency.target_atom_id,
        "type": dependency.type,
    }


@router.get("/{atom_id}/dependencies")
def list_dependencies(atom_id: str, session: SessionDep, actor: AssetViewActorDep):
    return atom_dependency_service.list_dependencies(session, atom_id, actor.tenant_id)


@router.post("/{atom_id}/versions")
def create_version(
    atom_id: str, payload: AtomVersionCreate, session: SessionDep, actor: AssetEditActorDep
):
    version = atom_version_service.create_version(session, actor, atom_id, payload)
    return _version_response(version)


@router.post("/{atom_id}/variants")
def add_variant(
    atom_id: str, payload: VariantOptionCreate, session: SessionDep, actor: AssetEditActorDep
):
    detail = atom_detail_service.get_atom_detail(session, atom_id, actor.tenant_id)
    current = detail.get("current_version")
    if not current:
        raise conflict("NO_CURRENT_VERSION", "Atom has no current version")
    option = variant_service.add_option(session, actor, current["id"], payload)
    return _option_response(option)


@router.get("/{atom_id}/variants")
def list_variants(atom_id: str, session: SessionDep, actor: AssetViewActorDep):
    detail = atom_detail_service.get_atom_detail(session, atom_id, actor.tenant_id)
    return detail["variant_options"]


@router.post("/{atom_id}/derive")
def create_derived_variant(
    atom_id: str, payload: DerivedVariantCreate, session: SessionDep, actor: AssetEditActorDep
):
    detail = atom_detail_service.get_atom_detail(session, atom_id, actor.tenant_id)
    valid_ids = {version["id"] for version in detail["versions"]}
    if payload.base_atom_version_id not in valid_ids:
        raise bad_request(
            "VARIANT_BASE_MISMATCH",
            "base_atom_version_id does not belong to this atom",
        )
    variant = variant_service.create_derived(session, actor, payload)
    return _variant_response(variant)


def _version_response(version) -> dict:
    return {
        "id": version.id,
        "atom_id": version.atom_id,
        "semver": version.semver,
        "status": version.status,
        "statement": version.statement,
        "content_hash": version.content_hash,
        "estimate": version.estimate,
        "published_at": version.published_at,
    }


def _option_response(option) -> dict:
    return {
        "id": option.id,
        "atom_version_id": option.atom_version_id,
        "key": option.key,
        "name": option.name,
        "type": option.type,
        "required": option.required,
        "default_value": option.default_value,
        "options": option.options,
        "estimate_delta": option.estimate_delta,
    }


def _variant_response(variant) -> dict:
    return {
        "id": variant.id,
        "code": variant.code,
        "name": variant.name,
        "base_atom_version_id": variant.base_atom_version_id,
        "project_id": variant.project_id,
        "variant_kind": variant.variant_kind,
        "delta": variant.delta,
        "status": variant.status,
        "merge_status": variant.merge_status,
        "promoted_to_version_id": variant.promoted_to_version_id,
    }
