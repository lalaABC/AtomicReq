"""原子详情与版本对比：只读的详情聚合、版本比较与版本摘要。

从 atom_service 拆出（行数与职责治理）：这里不发审计、不写库；
依赖列表复用 atom_dependency_service。
"""

from typing import Any, cast

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.core.errors import bad_request
from app.models import (
    AcceptanceCriterion,
    AtomFamily,
    AtomVersion,
    ProjectRequirement,
    VariantOption,
)
from app.services.atom_dependency_service import list_dependencies
from app.services.atom_quality import quality_checks
from app.services.atom_version_service import require_atom, require_version
from app.services.common import canonical_json, estimate_total


def get_atom_detail(session: Session, atom_id: str, tenant_id: str) -> dict[str, Any]:
    atom = require_atom(session, atom_id, tenant_id)
    versions = session.exec(
        select(AtomVersion)
        .where(AtomVersion.atom_id == atom_id)
        .order_by(col(AtomVersion.created_at).desc())
    ).all()
    current = session.get(AtomVersion, atom.current_version_id) if atom.current_version_id else None
    options = (
        session.exec(select(VariantOption).where(VariantOption.atom_version_id == current.id)).all()
        if current
        else []
    )
    criteria = (
        session.exec(
            select(AcceptanceCriterion)
            .where(
                AcceptanceCriterion.owner_type == "atom_version",
                AcceptanceCriterion.owner_id == current.id,
            )
            .order_by(col(AcceptanceCriterion.seq))
        ).all()
        if current
        else []
    )
    quality_score, quality_items = (0.0, [])
    if current:
        quality_score, quality_items = quality_checks(
            session, atom, current, list(options), list(criteria)
        )
    usage_count = int(
        session.exec(
            select(func.count(cast(Any, ProjectRequirement.id)))
            .join(AtomVersion, col(AtomVersion.id) == ProjectRequirement.atom_version_id)
            .where(
                AtomVersion.atom_id == atom_id,
                ProjectRequirement.tenant_id == tenant_id,
            )
        ).one()
    )
    dependencies = list_dependencies(session, atom_id, tenant_id)
    return {
        "id": atom.id,
        "code": atom.code,
        "name": atom.name,
        "aliases": atom.aliases,
        "tags": atom.tags,
        "module_path": atom.module_path,
        "family_id": atom.family_id,
        "family_name": (found.name if (found := session.get(AtomFamily, atom.family_id)) else None),
        "module_id": atom.module_id,
        "domain": atom.domain,
        "reuse_scope": atom.reuse_scope,
        "stability": atom.stability,
        "complexity": atom.complexity,
        "quality_score": quality_score,
        "usage_count": usage_count,
        "status": atom.status,
        "current_version": _version_summary(current) if current else None,
        "versions": [_version_summary(version) for version in versions],
        "variant_options": [
            {
                "id": option.id,
                "key": option.key,
                "name": option.name,
                "type": option.type,
                "required": option.required,
                "default_value": option.default_value,
                "options": option.options,
                "estimate_delta": option.estimate_delta,
            }
            for option in options
        ],
        "acceptance_criteria": [
            {
                "id": criterion.id,
                "seq": criterion.seq,
                "scenario": criterion.scenario,
                "given": criterion.given,
                "when": criterion.when,
                "then": criterion.then,
                "variant_condition": criterion.variant_condition,
                "category": criterion.category,
            }
            for criterion in criteria
        ],
        "quality_checks": quality_items,
        "dependencies": dependencies,
        "scope": current.scope if current else {},
        "content": current.content if current else {},
        "rules": current.rules if current else [],
        "exclusions": current.exclusions if current else [],
    }


def compare_versions(
    session: Session,
    atom_id: str,
    left_version_id: str,
    right_version_id: str,
    tenant_id: str,
) -> dict[str, Any]:
    require_atom(session, atom_id, tenant_id)
    left = require_version(session, left_version_id, tenant_id)
    right = require_version(session, right_version_id, tenant_id)
    if left.atom_id != atom_id or right.atom_id != atom_id:
        raise bad_request("VERSION_MISMATCH", "Both versions must belong to the atom")

    def block(version: AtomVersion) -> dict[str, Any]:
        return {
            "id": version.id,
            "semver": version.semver,
            "status": version.status,
            "statement": version.statement,
            "created_at": version.created_at.isoformat() if version.created_at else None,
            "published_at": version.published_at.isoformat() if version.published_at else None,
            "content_hash": version.content_hash,
        }

    changed: dict[str, Any] = {}
    for field in ("statement", "scope", "content", "estimate"):
        left_value = getattr(left, field)
        right_value = getattr(right, field)
        if canonical_json(left_value) != canonical_json(right_value):
            changed[field] = {"left": left_value, "right": right_value}

    def list_diff(left_items: list, right_items: list) -> dict[str, Any]:
        left_map = {canonical_json(item): item for item in left_items or []}
        right_map = {canonical_json(item): item for item in right_items or []}
        return {
            "added": [right_map[key] for key in right_map if key not in left_map],
            "removed": [left_map[key] for key in left_map if key not in right_map],
        }

    def normalized_acceptance(items: list) -> list:
        normalized = []
        for item in items or []:
            if isinstance(item, dict):
                normalized.append(
                    {
                        key: item.get(key)
                        for key in (
                            "scenario",
                            "given",
                            "when",
                            "then",
                            "category",
                            "variant_condition",
                        )
                    }
                )
            else:
                normalized.append(item)
        return normalized

    list_changes = {
        "rules": list_diff(left.rules, right.rules),
        "exclusions": list_diff(left.exclusions, right.exclusions),
        "acceptance": list_diff(
            normalized_acceptance(left.acceptance),
            normalized_acceptance(right.acceptance),
        ),
    }
    estimate_changes = {
        dim: {"left": (left.estimate or {}).get(dim), "right": (right.estimate or {}).get(dim)}
        for dim in sorted(set((left.estimate or {}) | (right.estimate or {})))
        if (left.estimate or {}).get(dim) != (right.estimate or {}).get(dim)
    }
    return {
        "atom_id": atom_id,
        "left": block(left),
        "right": block(right),
        "changed_fields": list(changed.keys()),
        "changed": changed,
        "lists": list_changes,
        "estimate": estimate_changes,
    }


def _version_summary(version: AtomVersion) -> dict[str, Any]:
    return {
        "id": version.id,
        "semver": version.semver,
        "status": version.status,
        "statement": version.statement,
        "content_hash": version.content_hash,
        "estimate": version.estimate,
        "estimate_total": estimate_total(version.estimate),
        "published_at": version.published_at,
    }
