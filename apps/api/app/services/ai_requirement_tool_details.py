"""只读工具的资产详情展开：L1 方案、L2 模块变体、L3 标准功能。

从 ai_requirement_tools 拆出（单文件行数治理）。只返回启用资产与已发布
标准功能，同租户草稿方案、草稿模块、草稿功能都不可见。
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import Atom, AtomVersion, IndustrySolution, ModuleVariant
from app.services.ai_requirement_tool_summary import module_summaries, solution_summaries
from app.services.asset_hierarchy_service_solutions import get_industry_solution
from app.services.asset_hierarchy_service_variants import get_module_variant
from app.services.common import round_hours


def _short(text: Any, limit: int = 120) -> str:
    return str(text or "").strip()[:limit]


def _require_asset_code(value: Any) -> str:
    code = str(value or "").strip()
    if not code:
        raise ValueError("code 不能为空")
    return code


def _solution_detail(session: Session, actor: Actor, code: str) -> dict[str, Any]:
    solution = session.exec(
        select(IndustrySolution).where(
            IndustrySolution.tenant_id == actor.tenant_id,
            IndustrySolution.code == code.upper(),
            IndustrySolution.status == "active",
        )
    ).first()
    if solution is None:
        raise ValueError(f"未找到已启用的行业方案 {code}")
    detail = get_industry_solution(session, actor.tenant_id, solution.id)
    modules = [
        module for module in (detail.get("modules") or []) if module.get("status") == "active"
    ]
    stats = solution_summaries(session, actor.tenant_id, [solution.id]).get(solution.id, {})
    module_stats = stats.get("modules", {})
    return {
        "tier": "solution",
        "code": detail["code"],
        "name": detail["name"],
        "industry_name": detail.get("industry_name"),
        "description": detail.get("description"),
        "module_count": stats.get("module_count", 0),
        "item_count": stats.get("item_count", 0),
        "total_hours": stats.get("total_hours", 0.0),
        "modules": [
            {
                "code": module.get("code"),
                "name": module.get("name"),
                "diff_note": _short(module.get("diff_note"), 60),
                "total_hours": module_stats.get(module["module_variant_id"], {}).get(
                    "total_hours", 0.0
                ),
                "item_count": module_stats.get(module["module_variant_id"], {}).get(
                    "item_count", 0
                ),
            }
            for module in modules
        ],
    }


def _module_detail(session: Session, actor: Actor, code: str) -> dict[str, Any]:
    variant = session.exec(
        select(ModuleVariant).where(
            ModuleVariant.tenant_id == actor.tenant_id,
            ModuleVariant.code == code.upper(),
            ModuleVariant.status == "active",
        )
    ).first()
    if variant is None:
        raise ValueError(f"未找到已启用的模块变体 {code}")
    detail = get_module_variant(session, actor.tenant_id, variant.id)
    items = [item for group in detail.get("groups") or [] for item in group.get("items") or []]
    atom_ids = {item.get("atom_id") for item in items if item.get("atom_id")}
    version_ids = {item.get("atom_version_id") for item in items if item.get("atom_version_id")}
    published_atoms = (
        set(
            session.exec(
                select(Atom.id).where(
                    Atom.tenant_id == actor.tenant_id,
                    Atom.status == "published",
                    col(Atom.id).in_(atom_ids),
                )
            ).all()
        )
        if atom_ids
        else set()
    )
    published_versions = (
        set(
            session.exec(
                select(AtomVersion.id).where(
                    AtomVersion.tenant_id == actor.tenant_id,
                    AtomVersion.status == "published",
                    col(AtomVersion.id).in_(version_ids),
                )
            ).all()
        )
        if version_ids
        else set()
    )
    features: list[dict[str, Any]] = []
    for group in detail.get("groups") or []:
        for item in group.get("items") or []:
            if item.get("atom_id") not in published_atoms:
                continue
            if item.get("atom_version_id") not in published_versions:
                continue
            features.append(
                {
                    "group": group.get("feature_group"),
                    "code": item.get("atom_code"),
                    "name": item.get("atom_name"),
                    "hours": round_hours(
                        sum(
                            float(v)
                            for v in (item.get("effective_estimate") or {}).values()
                            if isinstance(v, (int, float)) and not isinstance(v, bool)
                        )
                    ),
                }
            )
    stats = module_summaries(session, actor.tenant_id, [variant.id]).get(variant.id, {})
    return {
        "tier": "module",
        "code": detail["code"],
        "name": detail["name"],
        "diff_note": detail.get("diff_note"),
        "item_count": stats.get("item_count", 0),
        "total_hours": stats.get("total_hours", 0.0),
        "features": features,
    }


def _atom_detail(session: Session, actor: Actor, code: str) -> dict[str, Any]:
    atom = session.exec(
        select(Atom).where(
            Atom.tenant_id == actor.tenant_id,
            Atom.code == code.upper(),
            Atom.status == "published",
        )
    ).first()
    if atom is None:
        raise ValueError(f"未找到已发布的标准功能 {code}")
    version = session.get(AtomVersion, atom.current_version_id) if atom.current_version_id else None
    if version is None or version.status != "published":
        raise ValueError(f"标准功能 {code} 还没有已发布版本")
    return {
        "tier": "atom",
        "code": atom.code,
        "name": atom.name,
        "module_path": atom.module_path,
        "status": atom.status,
        "description": version.statement,
        "rules": [str(rule) for rule in (version.rules or [])],
        "estimate": version.estimate if isinstance(version.estimate, dict) else {},
        "acceptance": [str(item) for item in (version.acceptance or [])],
    }


def get_asset_detail(session: Session, actor: Actor, *, tier: Any, code: Any) -> dict[str, Any]:
    """展开 L1 行业方案的模块、L2 模块变体的标准功能，或 L3 标准功能的详情。"""
    resolved_tier = str(tier or "").strip().lower()
    if resolved_tier not in ("solution", "module", "atom"):
        raise ValueError("tier 必须是 solution / module / atom")
    clean_code = _require_asset_code(code)
    if resolved_tier == "solution":
        return _solution_detail(session, actor, clean_code)
    if resolved_tier == "module":
        return _module_detail(session, actor, clean_code)
    return _atom_detail(session, actor, clean_code)
