"""模块变体内标准功能的 Copy-on-Write 编辑（3 种策略）。

从 asset_hierarchy_service.edit_feature_cow 拆出（复杂度治理）：
- edit_local_override：策略 C，只改本行覆盖字段，不动 Atom / AtomVersion；
- edit_fork_variant：策略 A，派生新 Atom + 发布版 AtomVersion，只替换本行；
- edit_update_master：策略 B，在源 Atom 上发新 minor 版本并同步全部引用行。
落库顺序、审计动作、提交边界与原实现逐一等价；返回 dict 不含 "variant" 键，
由调用方（编排器）统一补挂 get_module_variant 结果。
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import conflict
from app.models import Atom, AtomVersion, ModuleVariant, ModuleVariantItem
from app.schemas.asset_hierarchy import EditFeatureCowRequest
from app.services import audit_service
from app.services.atom_version_service import sync_acceptance, version_payload
from app.services.common import (
    bump_semver,
    canonical_hash,
    normalize_estimate,
    validate_semver,
)

VARIANT_CODE_SUFFIX_RE = re.compile(r"^(.*)-V(\d+)$")


def _next_variant_code(session: Session, tenant_id: str, source_code: str) -> str:
    match = VARIANT_CODE_SUFFIX_RE.match(source_code.upper())
    base_code = match.group(1) if match else source_code.upper()
    start = int(match.group(2)) + 1 if match else 2
    candidate_num = start
    while True:
        candidate = f"{base_code}-V{candidate_num}"
        exists = session.exec(
            select(Atom.id).where(Atom.tenant_id == tenant_id, Atom.code == candidate)
        ).first()
        if exists is None:
            return candidate
        candidate_num += 1


def _next_minor_semver(session: Session, atom_id: str, fallback_semver: str) -> str:
    versions = session.exec(select(AtomVersion.semver).where(AtomVersion.atom_id == atom_id)).all()
    parsed: list[tuple[int, int, int]] = []
    existing_set: set[str] = set()
    for sv in versions:
        existing_set.add(sv)
        try:
            parts = tuple(int(p) for p in validate_semver(sv).split("."))
            parsed.append(parts)  # type: ignore[arg-type]
        except ValueError:
            continue
    if parsed:
        major, minor, patch = max(parsed)
        candidate = bump_semver(f"{major}.{minor}.{patch}", "minor")
    else:
        candidate = bump_semver(fallback_semver, "minor")
    while candidate in existing_set:
        candidate = bump_semver(candidate, "minor")
    return candidate


def _apply_cow_item_overrides(
    target: ModuleVariantItem, payload: EditFeatureCowRequest, *, reset: bool = False
) -> None:
    """把表单里的行级覆盖写回目标行；reset=True 时未提供覆盖则清空本地估时。"""
    if payload.feature_group is not None:
        target.feature_group = payload.feature_group.strip()
    if payload.requirement_mode is not None:
        target.requirement_mode = payload.requirement_mode
    if payload.clear_local_estimate_override:
        target.local_estimate_override = None
    elif payload.local_estimate_override is not None:
        target.local_estimate_override = normalize_estimate(payload.local_estimate_override)
    elif reset:
        target.local_estimate_override = None


def _cow_merged_fields(
    payload: EditFeatureCowRequest, source_version: AtomVersion
) -> dict[str, Any]:
    """合并表单与源版本字段：表单未提供的字段沿用源版本。"""
    return {
        "statement": payload.statement
        if payload.statement is not None
        else source_version.statement,
        "scope": payload.scope if payload.scope is not None else dict(source_version.scope or {}),
        "content": payload.content
        if payload.content is not None
        else dict(source_version.content or {}),
        "rules": payload.rules if payload.rules is not None else list(source_version.rules or []),
        "exclusions": payload.exclusions
        if payload.exclusions is not None
        else list(source_version.exclusions or []),
        "estimate": normalize_estimate(payload.estimate)
        if payload.estimate is not None
        else normalize_estimate(source_version.estimate),
        "acceptance": payload.acceptance
        if payload.acceptance is not None
        else list(source_version.acceptance or []),
    }


def edit_local_override(
    session: Session,
    actor: Actor,
    *,
    variant: ModuleVariant,
    item: ModuleVariantItem,
    source_atom: Atom,
    source_version: AtomVersion,
    payload: EditFeatureCowRequest,
    now: datetime,
) -> dict[str, Any]:
    """策略 C：local_override — never touches Atom / AtomVersion."""
    before = {
        "feature_group": item.feature_group,
        "requirement_mode": item.requirement_mode,
        "local_estimate_override": item.local_estimate_override,
    }
    _apply_cow_item_overrides(item, payload)
    session.add(item)
    variant.updated_at = now
    session.add(variant)
    audit_service.record(
        session,
        actor,
        object_type="module_variant_item",
        object_id=item.id,
        action="cow_local_override",
        before=before,
        after={
            "feature_group": item.feature_group,
            "requirement_mode": item.requirement_mode,
            "local_estimate_override": item.local_estimate_override,
        },
    )
    session.commit()
    return {
        "strategy": "local_override",
        "module_variant_id": variant.id,
        "item_id": item.id,
        "source_atom_id": source_atom.id,
        "atom_id": source_atom.id,
        "atom_code": source_atom.code,
        "atom_version_id": source_version.id,
        "semver": source_version.semver,
        "affected_module_variant_ids": [variant.id],
    }


def edit_fork_variant(
    session: Session,
    actor: Actor,
    *,
    variant: ModuleVariant,
    item: ModuleVariantItem,
    source_atom: Atom,
    source_version: AtomVersion,
    payload: EditFeatureCowRequest,
    now: datetime,
    merged: dict[str, Any],
) -> dict[str, Any]:
    """策略 A：fork_variant — derive new Atom + published AtomVersion，replace ONLY this row."""
    if payload.new_code:
        new_code = payload.new_code.strip().upper()
        if session.exec(
            select(Atom.id).where(Atom.tenant_id == actor.tenant_id, Atom.code == new_code)
        ).first():
            raise conflict("ATOM_CODE_EXISTS", f"Atom code already exists: {new_code}")
    else:
        new_code = _next_variant_code(session, actor.tenant_id, source_atom.code)

    new_atom = Atom(
        tenant_id=actor.tenant_id,
        code=new_code,
        name=(payload.name.strip() if payload.name else source_atom.name),
        aliases=list(source_atom.aliases or []),
        tags=list(source_atom.tags or []),
        owner_id=actor.id,
        family_id=source_atom.family_id,
        module_id=source_atom.module_id,
        domain=source_atom.domain,
        module_path=source_atom.module_path,
        reuse_scope=source_atom.reuse_scope,
        stability=source_atom.stability,
        complexity=source_atom.complexity,
        quality_score=source_atom.quality_score,
        status="published",
        created_at=now,
        updated_at=now,
    )
    session.add(new_atom)
    session.flush()

    new_version = AtomVersion(
        tenant_id=actor.tenant_id,
        atom_id=new_atom.id,
        semver="1.0.0",
        status="published",
        statement=merged["statement"],
        scope=merged["scope"],
        content=merged["content"],
        rules=merged["rules"],
        exclusions=merged["exclusions"],
        estimate=merged["estimate"],
        acceptance=merged["acceptance"],
        content_hash="",
        published_at=now,
        published_by=actor.id,
        created_by=actor.id,
        created_at=now,
    )
    new_version.content_hash = canonical_hash(version_payload(new_version))
    session.add(new_version)
    session.flush()

    new_atom.current_version_id = new_version.id
    session.add(new_atom)
    sync_acceptance(session, new_version, merged["acceptance"])

    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, new_atom.id)

    # Replace ONLY this item in the current module variant
    item.atom_id = new_atom.id
    item.atom_version_id = new_version.id
    _apply_cow_item_overrides(item, payload, reset=True)
    session.add(item)

    variant.updated_at = now
    session.add(variant)
    audit_service.record(
        session,
        actor,
        object_type="module_variant_item",
        object_id=item.id,
        action="cow_fork_variant",
        before={"atom_id": source_atom.id, "atom_code": source_atom.code},
        after={
            "atom_id": new_atom.id,
            "atom_code": new_atom.code,
            "atom_version_id": new_version.id,
        },
    )
    session.commit()
    return {
        "strategy": "fork_variant",
        "module_variant_id": variant.id,
        "item_id": item.id,
        "source_atom_id": source_atom.id,
        "atom_id": new_atom.id,
        "atom_code": new_atom.code,
        "atom_version_id": new_version.id,
        "semver": new_version.semver,
        "affected_module_variant_ids": [variant.id],
    }


def edit_update_master(
    session: Session,
    actor: Actor,
    *,
    variant: ModuleVariant,
    item: ModuleVariantItem,
    source_atom: Atom,
    source_version: AtomVersion,
    payload: EditFeatureCowRequest,
    now: datetime,
    merged: dict[str, Any],
) -> dict[str, Any]:
    """策略 B：update_master — 源 Atom 上发新 minor 版本并同步全部引用行。

    NEVER touch Baseline or ProjectReview.
    """
    next_semver = _next_minor_semver(session, source_atom.id, source_version.semver)
    if payload.name is not None:
        source_atom.name = payload.name.strip()

    new_version = AtomVersion(
        tenant_id=actor.tenant_id,
        atom_id=source_atom.id,
        semver=next_semver,
        status="published",
        statement=merged["statement"],
        scope=merged["scope"],
        content=merged["content"],
        rules=merged["rules"],
        exclusions=merged["exclusions"],
        estimate=merged["estimate"],
        acceptance=merged["acceptance"],
        content_hash="",
        supersedes_id=source_atom.current_version_id or source_version.id,
        published_at=now,
        published_by=actor.id,
        created_by=actor.id,
        created_at=now,
    )
    new_version.content_hash = canonical_hash(version_payload(new_version))
    session.add(new_version)
    session.flush()

    source_atom.current_version_id = new_version.id
    source_atom.status = "published"
    source_atom.updated_at = now
    session.add(source_atom)
    sync_acceptance(session, new_version, merged["acceptance"])

    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, source_atom.id)

    # Sync all ModuleVariantItem rows referencing this atom in the same tenant
    referencing_items = list(
        session.exec(
            select(ModuleVariantItem).where(
                ModuleVariantItem.tenant_id == actor.tenant_id,
                ModuleVariantItem.atom_id == source_atom.id,
            )
        ).all()
    )
    affected_variant_ids: set[str] = set()
    for ref_item in referencing_items:
        ref_item.atom_version_id = new_version.id
        if ref_item.id == item.id:
            _apply_cow_item_overrides(ref_item, payload)
        session.add(ref_item)
        affected_variant_ids.add(ref_item.module_variant_id)

    if affected_variant_ids:
        affected_variants = session.exec(
            select(ModuleVariant).where(col(ModuleVariant.id).in_(affected_variant_ids))
        ).all()
        for mv in affected_variants:
            mv.updated_at = now
            session.add(mv)

    audit_service.record(
        session,
        actor,
        object_type="atom",
        object_id=source_atom.id,
        action="cow_update_master",
        before={"atom_version_id": source_version.id, "semver": source_version.semver},
        after={
            "atom_version_id": new_version.id,
            "semver": new_version.semver,
            "affected_module_variant_ids": sorted(affected_variant_ids),
        },
    )
    session.commit()
    return {
        "strategy": "update_master",
        "module_variant_id": variant.id,
        "item_id": item.id,
        "source_atom_id": source_atom.id,
        "atom_id": source_atom.id,
        "atom_code": source_atom.code,
        "atom_version_id": new_version.id,
        "semver": new_version.semver,
        "affected_module_variant_ids": sorted(affected_variant_ids),
    }
