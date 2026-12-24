import re
from typing import Any

from sqlmodel import Session, col, select

from app.core.errors import not_found
from app.models import AtomFamily, IndustrySolution, ModuleVariant, ModuleVariantItem

VARIANT_CODE_SUFFIX_RE = re.compile(r"^(.*)-V(\d+)$")


class AssetInUseError(Exception):
    """Raised when deleting an asset that is still referenced by downstream assets."""

    def __init__(self, code: str, message: str, references: list[dict[str, Any]]) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.references = references


def normalize_codes(codes: list[str] | None) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in codes or []:
        code = str(raw).strip().upper()
        if code and code not in seen:
            seen.add(code)
            result.append(code)
    return result


def _require_solution(session: Session, solution_id: str, tenant_id: str) -> IndustrySolution:
    solution = session.get(IndustrySolution, solution_id)
    if solution is None or solution.tenant_id != tenant_id:
        raise not_found("industry_solution", solution_id)
    return solution


def _require_module_variant(session: Session, variant_id: str, tenant_id: str) -> ModuleVariant:
    variant = session.get(ModuleVariant, variant_id)
    if variant is None or variant.tenant_id != tenant_id:
        raise not_found("module_variant", variant_id)
    return variant


def _require_module_variant_item(
    session: Session, variant_id: str, item_id: str, tenant_id: str
) -> ModuleVariantItem:
    item = session.get(ModuleVariantItem, item_id)
    if item is None or item.tenant_id != tenant_id or item.module_variant_id != variant_id:
        raise not_found("module_variant_item", item_id)
    return item


def _validate_module_family(session: Session, tenant_id: str, module_id: str | None) -> None:
    if module_id is None:
        return
    family = session.get(AtomFamily, module_id)
    if family is None or family.tenant_id != tenant_id or family.status != "active":
        raise not_found("atom_family", module_id)


def _atom_shared_counts(session: Session, tenant_id: str, atom_ids: set[str]) -> dict[str, int]:
    if not atom_ids:
        return {}
    rows = session.exec(
        select(ModuleVariantItem.atom_id, ModuleVariantItem.module_variant_id).where(
            ModuleVariantItem.tenant_id == tenant_id,
            col(ModuleVariantItem.atom_id).in_(atom_ids),
        )
    ).all()
    by_atom: dict[str, set[str]] = {}
    for atom_id, mv_id in rows:
        by_atom.setdefault(atom_id, set()).add(mv_id)
    return {atom_id: len(mv_ids) for atom_id, mv_ids in by_atom.items()}
