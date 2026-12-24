from typing import Any

from sqlmodel import Session, col, select

from app.models import IndustrySolution, ModuleVariant, ModuleVariantItem, SolutionModuleBinding
from app.services.asset_hierarchy_service_common import _require_module_variant
from app.services.atom_version_service import require_atom


def get_atom_lineage(session: Session, tenant_id: str, atom_id: str) -> dict[str, Any]:
    atom = require_atom(session, atom_id, tenant_id)
    rows = session.exec(
        select(ModuleVariantItem, ModuleVariant)
        .join(ModuleVariant, col(ModuleVariant.id) == ModuleVariantItem.module_variant_id)
        .where(
            ModuleVariantItem.tenant_id == tenant_id,
            ModuleVariantItem.atom_id == atom.id,
            ModuleVariant.tenant_id == tenant_id,
        )
        .order_by(ModuleVariant.code, col(ModuleVariantItem.sort_order))
    ).all()

    module_variants = [
        {
            "module_variant_id": mv.id,
            "code": mv.code,
            "name": mv.name,
            "status": mv.status,
            "item_id": item.id,
            "feature_group": item.feature_group,
            "requirement_mode": item.requirement_mode,
            "atom_version_id": item.atom_version_id,
        }
        for item, mv in rows
    ]
    return {
        "atom_id": atom.id,
        "atom_code": atom.code,
        "atom_name": atom.name,
        "reference_count": len(module_variants),
        "module_variants": module_variants,
    }


def get_module_variant_lineage(session: Session, tenant_id: str, variant_id: str) -> dict[str, Any]:
    variant = _require_module_variant(session, variant_id, tenant_id)
    rows = session.exec(
        select(SolutionModuleBinding, IndustrySolution)
        .join(IndustrySolution, col(IndustrySolution.id) == SolutionModuleBinding.solution_id)
        .where(
            SolutionModuleBinding.tenant_id == tenant_id,
            SolutionModuleBinding.module_variant_id == variant.id,
            IndustrySolution.tenant_id == tenant_id,
        )
        .order_by(IndustrySolution.code, col(SolutionModuleBinding.sort_order))
    ).all()

    industry_solutions = [
        {
            "solution_id": sol.id,
            "code": sol.code,
            "name": sol.name,
            "industry_name": sol.industry_name,
            "status": sol.status,
            "sort_order": binding.sort_order,
        }
        for binding, sol in rows
    ]
    return {
        "module_variant_id": variant.id,
        "code": variant.code,
        "name": variant.name,
        "reference_count": len(industry_solutions),
        "industry_solutions": industry_solutions,
    }
