"""只读工具的「仅已发布汇总」：L1 方案 / L2 模块的条数与工时。

口径与 `_module_detail` 的 features 一致：只统计 active 模块下、
Atom 已发布且版本已发布的功能；草稿模块、草稿功能、草稿版本一律不计。

方案语境（tier=solution）再叠加 `_build_solution_detail` 的关闭口径：
`requirement_mode == 'optional'` 且 atom code 在方案 `disabled_atom_codes`
里的条目不计入条数与工时；模块语境没有方案上下文，按模块全部已发布功能算。

查询次数只与传入的资产数量有关（固定几条批量查询），与目录规模无关；
调用方先做 slim 检索、只对 top 结果调这里。
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.models import (
    Atom,
    AtomVersion,
    IndustrySolution,
    ModuleVariant,
    ModuleVariantItem,
    SolutionModuleBinding,
)
from app.services.asset_hierarchy_service_common import normalize_codes
from app.services.common import round_hours

# variant_id -> [(atom_code, requirement_mode, estimate)]
_VariantItem = tuple[str, str, dict]


def _estimate_hours(estimate: Any) -> float:
    data = estimate if isinstance(estimate, dict) else {}
    return round_hours(
        sum(
            float(value)
            for value in data.values()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        )
    )


def _variant_items(
    session: Session, tenant_id: str, variant_ids: list[str]
) -> dict[str, list[_VariantItem]]:
    """variant_id -> [(atom_code, requirement_mode, estimate)]（仅已发布）。"""
    if not variant_ids:
        return {}
    rows = session.exec(
        select(ModuleVariantItem)
        .join(ModuleVariant, col(ModuleVariant.id) == ModuleVariantItem.module_variant_id)
        .where(
            ModuleVariantItem.tenant_id == tenant_id,
            col(ModuleVariant.tenant_id) == tenant_id,
            col(ModuleVariant.status) == "active",
            col(ModuleVariantItem.module_variant_id).in_(variant_ids),
        )
    ).all()
    if not rows:
        return {}
    atom_ids = {row.atom_id for row in rows}
    version_ids = {row.atom_version_id for row in rows}
    published_atoms = {
        row.id: row
        for row in session.exec(
            select(Atom).where(
                Atom.tenant_id == tenant_id,
                Atom.status == "published",
                col(Atom.id).in_(atom_ids),
            )
        ).all()
    }
    published_versions = {
        row.id: row
        for row in session.exec(
            select(AtomVersion).where(
                AtomVersion.tenant_id == tenant_id,
                AtomVersion.status == "published",
                col(AtomVersion.id).in_(version_ids),
            )
        ).all()
    }
    grouped: dict[str, list[_VariantItem]] = {}
    for row in rows:
        atom = published_atoms.get(row.atom_id)
        if atom is None or row.atom_version_id not in published_versions:
            continue
        effective = (
            row.local_estimate_override
            if row.local_estimate_override is not None
            else published_versions[row.atom_version_id].estimate
        )
        grouped.setdefault(row.module_variant_id, []).append(
            (atom.code.upper(), row.requirement_mode, effective or {})
        )
    return grouped


def _tally(items: list[_VariantItem], disabled: set[str] | None = None) -> dict[str, Any]:
    """按方案语境统计：可选且被方案关闭的功能不计入。"""
    counted = [
        item
        for item in items
        if disabled is None or item[1] != "optional" or item[0] not in disabled
    ]
    return {
        "item_count": len(counted),
        "total_hours": round_hours(sum(_estimate_hours(item[2]) for item in counted)),
    }


def module_summaries(
    session: Session, tenant_id: str, variant_ids: list[str]
) -> dict[str, dict[str, Any]]:
    """按模块变体返回 {item_count, total_hours}，只统计已发布功能。"""
    grouped = _variant_items(session, tenant_id, variant_ids)
    return {variant_id: _tally(items) for variant_id, items in grouped.items()}


def solution_summaries(
    session: Session, tenant_id: str, solution_ids: list[str]
) -> dict[str, dict[str, Any]]:
    """按行业方案返回 {module_count, item_count, total_hours, modules}。

    方案语境排除该方案已关闭的可选功能；同一模块被多个方案绑定时各按
    自己的 `disabled_atom_codes` 计算。
    """
    if not solution_ids:
        return {}
    solutions = {
        row.id: row
        for row in session.exec(
            select(IndustrySolution).where(
                IndustrySolution.tenant_id == tenant_id,
                col(IndustrySolution.id).in_(solution_ids),
            )
        ).all()
    }
    bindings = session.exec(
        select(SolutionModuleBinding).where(
            SolutionModuleBinding.tenant_id == tenant_id,
            col(SolutionModuleBinding.solution_id).in_(solution_ids),
        )
    ).all()
    variant_ids = sorted({binding.module_variant_id for binding in bindings})
    if not variant_ids:
        return {}
    active_variants = {
        row.id
        for row in session.exec(
            select(ModuleVariant).where(
                ModuleVariant.tenant_id == tenant_id,
                col(ModuleVariant.status) == "active",
                col(ModuleVariant.id).in_(variant_ids),
            )
        ).all()
    }
    grouped = _variant_items(session, tenant_id, sorted(active_variants))
    result: dict[str, dict[str, Any]] = {}
    for solution_id in solution_ids:
        solution = solutions.get(solution_id)
        if solution is None:
            continue
        disabled = set(normalize_codes(solution.disabled_atom_codes))
        bound = [
            binding.module_variant_id
            for binding in bindings
            if binding.solution_id == solution_id and binding.module_variant_id in active_variants
        ]
        modules = {
            variant_id: _tally(grouped.get(variant_id, []), disabled) for variant_id in bound
        }
        result[solution_id] = {
            "module_count": len(bound),
            "item_count": sum(stats["item_count"] for stats in modules.values()),
            "total_hours": round_hours(sum(stats["total_hours"] for stats in modules.values())),
            "modules": modules,
        }
    return result
