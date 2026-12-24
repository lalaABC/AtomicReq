from typing import Any

from sqlmodel import Session, col, select

from app.core.errors import bad_request
from app.models import (
    Atom,
    AtomVersion,
    IndustrySolution,
    ModuleVariant,
    ModuleVariantItem,
    SolutionModuleBinding,
)
from app.services.asset_hierarchy_service_common import _atom_shared_counts, normalize_codes
from app.services.common import estimate_total, estimate_totals, normalize_estimate, round_hours


def _build_variant_items_payload(
    session: Session,
    tenant_id: str,
    variant_id: str,
    *,
    disabled_atom_codes: set[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, float], float, dict[str, float], float]:
    """Return (items_payload, base_role_hours, base_total_hours, active_role_hours, active_total).

    返回五元组:items 载荷、基准角色工时、基准总工时、生效角色工时、生效总工时。
    """
    items = list(
        session.exec(
            select(ModuleVariantItem)
            .where(
                ModuleVariantItem.tenant_id == tenant_id,
                ModuleVariantItem.module_variant_id == variant_id,
            )
            .order_by(col(ModuleVariantItem.sort_order), ModuleVariantItem.id)
        ).all()
    )
    atom_ids = {item.atom_id for item in items}
    version_ids = {item.atom_version_id for item in items}

    atoms = (
        {row.id: row for row in session.exec(select(Atom).where(col(Atom.id).in_(atom_ids))).all()}
        if atom_ids
        else {}
    )
    versions = (
        {
            row.id: row
            for row in session.exec(
                select(AtomVersion).where(col(AtomVersion.id).in_(version_ids))
            ).all()
        }
        if version_ids
        else {}
    )
    shared_counts = _atom_shared_counts(session, tenant_id, atom_ids)

    all_estimates: list[dict[str, float]] = []
    active_estimates: list[dict[str, float]] = []
    result_items: list[dict[str, Any]] = []

    for item in items:
        atom = atoms.get(item.atom_id)
        version = versions.get(item.atom_version_id)
        base_estimate = normalize_estimate(version.estimate if version else {})
        override_estimate = (
            normalize_estimate(item.local_estimate_override)
            if item.local_estimate_override is not None
            else None
        )
        effective_estimate = override_estimate if override_estimate is not None else base_estimate
        atom_code = atom.code if atom else ""
        is_disabled = bool(
            disabled_atom_codes is not None
            and item.requirement_mode == "optional"
            and atom_code.upper() in disabled_atom_codes
        )

        all_estimates.append(effective_estimate)
        if not is_disabled:
            active_estimates.append(effective_estimate)

        result_items.append(
            {
                "id": item.id,
                "module_variant_id": item.module_variant_id,
                "atom_id": item.atom_id,
                "atom_code": atom_code,
                "atom_name": atom.name if atom else "",
                "atom_version_id": item.atom_version_id,
                "atom_semver": version.semver if version else None,
                "statement": version.statement if version else "",
                "feature_group": item.feature_group,
                "requirement_mode": item.requirement_mode,
                "sort_order": item.sort_order,
                "base_estimate": base_estimate,
                "local_estimate_override": override_estimate,
                "effective_estimate": effective_estimate,
                "effective_total_hours": estimate_total(effective_estimate),
                "disabled_in_solution": is_disabled,
                "shared_module_count": shared_counts.get(item.atom_id, 1),
            }
        )

    base_role_hours = estimate_totals(all_estimates)
    base_total_hours = estimate_total(base_role_hours)
    active_role_hours = estimate_totals(active_estimates)
    active_total_hours = estimate_total(active_role_hours)
    return result_items, base_role_hours, base_total_hours, active_role_hours, active_total_hours


def _group_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        groups.setdefault(item["feature_group"], []).append(item)
    return [
        {
            "feature_group": group_name,
            "item_count": len(group_items),
            "total_hours": round_hours(
                sum(
                    entry["effective_total_hours"]
                    for entry in group_items
                    if not entry["disabled_in_solution"]
                )
            ),
            "items": group_items,
        }
        for group_name, group_items in groups.items()
    ]


def _build_solution_detail(session: Session, solution: IndustrySolution) -> dict[str, Any]:
    disabled_codes = normalize_codes(solution.disabled_atom_codes)
    disabled_set = set(disabled_codes)

    bindings = list(
        session.exec(
            select(SolutionModuleBinding)
            .where(
                SolutionModuleBinding.tenant_id == solution.tenant_id,
                SolutionModuleBinding.solution_id == solution.id,
            )
            .order_by(col(SolutionModuleBinding.sort_order), SolutionModuleBinding.id)
        ).all()
    )
    variant_ids = [b.module_variant_id for b in bindings]
    variants = (
        {
            row.id: row
            for row in session.exec(
                select(ModuleVariant).where(col(ModuleVariant.id).in_(variant_ids))
            ).all()
        }
        if variant_ids
        else {}
    )

    bound_modules: list[dict[str, Any]] = []
    solution_active_estimates: list[dict[str, float]] = []
    active_item_count = 0
    disabled_item_count = 0

    for binding in bindings:
        mv = variants.get(binding.module_variant_id)
        if mv is None:
            continue
        items, base_role_hours, base_total_hours, active_role_hours, active_total_hours = (
            _build_variant_items_payload(
                session,
                solution.tenant_id,
                mv.id,
                disabled_atom_codes=disabled_set,
            )
        )
        for entry in items:
            if entry["disabled_in_solution"]:
                disabled_item_count += 1
            else:
                active_item_count += 1
                solution_active_estimates.append(entry["effective_estimate"])

        bound_modules.append(
            {
                "binding_id": binding.id,
                "sort_order": binding.sort_order,
                "module_variant_id": mv.id,
                "module_id": mv.module_id,
                "code": mv.code,
                "name": mv.name,
                "diff_note": mv.diff_note,
                "tech_stack": mv.tech_stack,
                "status": mv.status,
                "base_role_hours": base_role_hours,
                "base_total_hours": base_total_hours,
                "role_hours": active_role_hours,
                "total_hours": active_total_hours,
                "total_days": round_hours(active_total_hours / 8),
                "items": items,
                "groups": _group_items(items),
            }
        )

    role_hours = estimate_totals(solution_active_estimates)
    total_hours = estimate_total(role_hours)

    return {
        "id": solution.id,
        "industry_name": solution.industry_name,
        "code": solution.code,
        "name": solution.name,
        "description": solution.description,
        "terminals": solution.terminals,
        "tech_stack": solution.tech_stack,
        "disabled_atom_codes": disabled_codes,
        "rule_ids": solution.rule_ids,
        "flow_ids": solution.flow_ids,
        "status": solution.status,
        "module_count": len(bound_modules),
        "active_item_count": active_item_count,
        "disabled_item_count": disabled_item_count,
        "role_hours": role_hours,
        "total_hours": total_hours,
        "total_days": round_hours(total_hours / 8),
        "modules": bound_modules,
        "created_at": solution.created_at,
        "updated_at": solution.updated_at,
    }


def _validate_disableable_codes(
    session: Session, solution: IndustrySolution, target_codes: list[str]
) -> None:
    if not target_codes:
        return
    bindings = list(
        session.exec(
            select(SolutionModuleBinding.module_variant_id).where(
                SolutionModuleBinding.tenant_id == solution.tenant_id,
                SolutionModuleBinding.solution_id == solution.id,
            )
        ).all()
    )
    if not bindings:
        return
    rows = session.exec(
        select(Atom.code, ModuleVariantItem.requirement_mode)
        .join(Atom, col(Atom.id) == ModuleVariantItem.atom_id)
        .where(
            ModuleVariantItem.tenant_id == solution.tenant_id,
            col(ModuleVariantItem.module_variant_id).in_(bindings),
        )
    ).all()
    modes_by_code: dict[str, set[str]] = {}
    for code, mode in rows:
        modes_by_code.setdefault(code.upper(), set()).add(mode)
    for code in target_codes:
        modes = modes_by_code.get(code.upper())
        if modes and "optional" not in modes:
            raise bad_request(
                "REQUIRED_ATOM_CANNOT_DISABLE",
                f"标准功能 {code} 在本方案中为必选项，不可关闭",
            )
