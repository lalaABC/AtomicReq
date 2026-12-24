"""原子版本的质量评分：五维工时、验收、规则等维度逐项检查。

从 atom_service 拆出（行数与职责治理）：这里是只读的打分逻辑，不写库、
不发审计。
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from app.models import AcceptanceCriterion, Atom, AtomVersion, VariantOption

FIVE_DIMS = ("product", "design", "frontend", "backend", "test")


def quality_checks(
    session: Session,
    atom: Atom,
    version: AtomVersion,
    options: list[VariantOption] | None = None,
    criteria: list[AcceptanceCriterion] | None = None,
) -> tuple[float, list[dict[str, Any]]]:
    if options is None:
        options = list(
            session.exec(
                select(VariantOption).where(VariantOption.atom_version_id == version.id)
            ).all()
        )
    if criteria is None:
        criteria = list(
            session.exec(
                select(AcceptanceCriterion).where(
                    AcceptanceCriterion.owner_type == "atom_version",
                    AcceptanceCriterion.owner_id == version.id,
                )
            ).all()
        )
    scope = version.scope if isinstance(version.scope, dict) else {}
    terminals = scope.get("terminals") or []
    roles = scope.get("roles") or []
    estimate = version.estimate if isinstance(version.estimate, dict) else {}
    dims = [dim for dim in FIVE_DIMS if isinstance(estimate.get(dim), (int, float))]
    acceptance_items = version.acceptance or []
    main = any(c.category == "main" for c in criteria) or any(
        item.get("category", "main") == "main" for item in acceptance_items
    )
    exception = any(c.category in {"exception", "boundary", "permission"} for c in criteria) or any(
        item.get("category") in {"exception", "boundary", "permission"} for item in acceptance_items
    )
    checks = [
        {
            "key": "statement",
            "label": "需求描述",
            "passed": bool(version.statement.strip()),
            "points": 10,
            "blocking": True,
        },
        {
            "key": "terminals",
            "label": "适用终端",
            "passed": bool(terminals),
            "points": 8,
            "blocking": True,
        },
        {"key": "roles", "label": "适用角色", "passed": bool(roles), "points": 8, "blocking": True},
        {
            "key": "estimate",
            "label": "五维工时齐备",
            "passed": len(dims) == len(FIVE_DIMS),
            "points": 15,
            "blocking": True,
        },
        {
            "key": "rules",
            "label": "业务规则",
            "passed": bool(version.rules),
            "points": 10,
            "blocking": True,
        },
        {
            "key": "exclusions",
            "label": "排除项",
            "passed": bool(version.exclusions),
            "points": 5,
            "blocking": False,
        },
        {
            "key": "main_acceptance",
            "label": "主流程验收",
            "passed": main,
            "points": 10,
            "blocking": True,
        },
        {
            "key": "exception_acceptance",
            "label": "异常/边界验收",
            "passed": exception,
            "points": 10,
            "blocking": False,
        },
        {
            "key": "family",
            "label": "归属原子族",
            "passed": bool(atom.family_id),
            "points": 9,
            "blocking": False,
        },
        {"key": "tags", "label": "标签", "passed": bool(atom.tags), "points": 5, "blocking": False},
        {
            "key": "metadata",
            "label": "复用范围/稳定性/复杂度",
            "passed": bool(atom.reuse_scope and atom.stability and atom.complexity),
            "points": 10,
            "blocking": False,
        },
    ]
    score = round(sum(item["points"] for item in checks if item["passed"]), 1)
    return score, checks
