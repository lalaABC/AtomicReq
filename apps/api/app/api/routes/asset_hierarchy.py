from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.core.actor import AssetDeleteActorDep, AssetEditActorDep, AssetViewActorDep, SessionDep
from app.schemas.asset_hierarchy import (
    EditFeatureCowRequest,
    IndustrySolutionCreate,
    IndustrySolutionUpdate,
    ModuleVariantCreate,
    ModuleVariantItemCreate,
    ModuleVariantUpdate,
    SolutionDisabledAtomsRequest,
    SolutionModuleBindRequest,
)
from app.services import (
    asset_hierarchy_service_bindings,
    asset_hierarchy_service_edit,
    asset_hierarchy_service_lineage,
    asset_hierarchy_service_solutions,
    asset_hierarchy_service_variants,
)
from app.services.asset_hierarchy_service_common import AssetInUseError

router = APIRouter(tags=["asset-hierarchy"])


# ---------------------------------------------------------------------------
# L1 Industry Solutions
# ---------------------------------------------------------------------------


@router.get("/industry-solutions")
def list_industry_solutions(
    session: SessionDep,
    actor: AssetViewActorDep,
    industry_name: str | None = Query(default=None),
    status: str | None = Query(default=None),
):
    return asset_hierarchy_service_solutions.list_industry_solutions(
        session, actor.tenant_id, industry_name=industry_name, status_filter=status
    )


@router.post("/industry-solutions")
def create_industry_solution(
    payload: IndustrySolutionCreate, session: SessionDep, actor: AssetEditActorDep
):
    return asset_hierarchy_service_solutions.create_industry_solution(session, actor, payload)


@router.get("/industry-solutions/{solution_id}")
def get_industry_solution(solution_id: str, session: SessionDep, actor: AssetViewActorDep):
    return asset_hierarchy_service_solutions.get_industry_solution(
        session, actor.tenant_id, solution_id
    )


@router.patch("/industry-solutions/{solution_id}")
def update_industry_solution(
    solution_id: str,
    payload: IndustrySolutionUpdate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    return asset_hierarchy_service_solutions.update_industry_solution(
        session, actor, solution_id, payload
    )


@router.delete("/industry-solutions/{solution_id}")
def delete_industry_solution(solution_id: str, session: SessionDep, actor: AssetDeleteActorDep):
    return asset_hierarchy_service_solutions.delete_industry_solution(session, actor, solution_id)


@router.post("/industry-solutions/{solution_id}/modules")
def bind_solution_module(
    solution_id: str,
    payload: SolutionModuleBindRequest,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    return asset_hierarchy_service_bindings.bind_solution_module(
        session, actor, solution_id, payload
    )


@router.delete("/industry-solutions/{solution_id}/modules/{module_variant_id}")
def unbind_solution_module(
    solution_id: str,
    module_variant_id: str,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    return asset_hierarchy_service_bindings.unbind_solution_module(
        session, actor, solution_id, module_variant_id
    )


@router.patch("/industry-solutions/{solution_id}/disabled-atoms")
def update_solution_disabled_atoms(
    solution_id: str,
    payload: SolutionDisabledAtomsRequest,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    return asset_hierarchy_service_bindings.update_solution_disabled_atoms(
        session, actor, solution_id, payload
    )


# ---------------------------------------------------------------------------
# L2 Module Variants & Items + COW In-Place Feature Edit
# ---------------------------------------------------------------------------


@router.get("/module-variants")
def list_module_variants(
    session: SessionDep,
    actor: AssetViewActorDep,
    module_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
):
    return asset_hierarchy_service_variants.list_module_variants(
        session, actor.tenant_id, module_id=module_id, status_filter=status
    )


@router.post("/module-variants")
def create_module_variant(
    payload: ModuleVariantCreate, session: SessionDep, actor: AssetEditActorDep
):
    return asset_hierarchy_service_variants.create_module_variant(session, actor, payload)


@router.get("/module-variants/{variant_id}")
def get_module_variant(variant_id: str, session: SessionDep, actor: AssetViewActorDep):
    return asset_hierarchy_service_variants.get_module_variant(session, actor.tenant_id, variant_id)


@router.patch("/module-variants/{variant_id}")
def update_module_variant(
    variant_id: str,
    payload: ModuleVariantUpdate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    return asset_hierarchy_service_variants.update_module_variant(
        session, actor, variant_id, payload
    )


@router.delete("/module-variants/{variant_id}")
def delete_module_variant(variant_id: str, session: SessionDep, actor: AssetDeleteActorDep):
    try:
        return asset_hierarchy_service_variants.delete_module_variant(session, actor, variant_id)
    except AssetInUseError as exc:
        return JSONResponse(
            status_code=409,
            content={
                "success": False,
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "references": exc.references,
                },
                "references": exc.references,
            },
        )


@router.post("/module-variants/{variant_id}/items")
def add_module_variant_item(
    variant_id: str,
    payload: ModuleVariantItemCreate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    return asset_hierarchy_service_variants.add_module_variant_item(
        session, actor, variant_id, payload
    )


@router.delete("/module-variants/{variant_id}/items/{item_id}")
def remove_module_variant_item(
    variant_id: str,
    item_id: str,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    return asset_hierarchy_service_variants.remove_module_variant_item(
        session, actor, variant_id, item_id
    )


@router.post("/module-variants/{variant_id}/items/{item_id}/edit-feature")
def edit_feature_cow(
    variant_id: str,
    item_id: str,
    payload: EditFeatureCowRequest,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    return asset_hierarchy_service_edit.edit_feature_cow(
        session, actor, variant_id, item_id, payload
    )


# ---------------------------------------------------------------------------
# Bidirectional Lineage
# ---------------------------------------------------------------------------


@router.get("/asset-hierarchy/atoms/{atom_id}/lineage")
def get_atom_lineage(atom_id: str, session: SessionDep, actor: AssetViewActorDep):
    return asset_hierarchy_service_lineage.get_atom_lineage(session, actor.tenant_id, atom_id)


@router.get("/asset-hierarchy/module-variants/{variant_id}/lineage")
def get_module_variant_lineage(variant_id: str, session: SessionDep, actor: AssetViewActorDep):
    return asset_hierarchy_service_lineage.get_module_variant_lineage(
        session, actor.tenant_id, variant_id
    )
