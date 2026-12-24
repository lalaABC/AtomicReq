"""Catalog 导出：把租户下的原子库投影成可评审、可备份的 JSON 包。

从 catalog_service 拆出（行数与职责治理）：导出只读、无副作用，与导入
（写库、事务、错误汇总）天然分离。SCHEMA 常量随导出定义，导入侧从这里复用。
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.errors import not_found
from app.models import (
    Atom,
    AtomDependency,
    AtomFamily,
    AtomVersion,
    CompositionItem,
    CompositionTemplate,
    Tenant,
    VariantOption,
)

SCHEMA = "atomicreq.catalog.v1"


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def export_catalog(
    session: Session, tenant_id: str, *, include_archived: bool = False
) -> dict[str, Any]:
    tenant = session.get(Tenant, tenant_id)
    if tenant is None:
        raise not_found("tenant", tenant_id)
    families = session.exec(select(AtomFamily).where(AtomFamily.tenant_id == tenant_id)).all()
    atoms = session.exec(select(Atom).where(Atom.tenant_id == tenant_id).order_by(Atom.code)).all()
    if not include_archived:
        atoms = [atom for atom in atoms if atom.status != "archived"]
    atom_payloads: list[dict[str, Any]] = []
    for atom in atoms:
        versions = session.exec(
            select(AtomVersion)
            .where(AtomVersion.atom_id == atom.id)
            .order_by(col(AtomVersion.created_at))
        ).all()
        version_payloads: list[dict[str, Any]] = []
        for version in versions:
            variants = session.exec(
                select(VariantOption)
                .where(VariantOption.atom_version_id == version.id)
                .order_by(VariantOption.key)
            ).all()
            dependencies = session.exec(
                select(AtomDependency).where(AtomDependency.source_version_id == version.id)
            ).all()
            dependency_payloads = []
            for dependency in dependencies:
                target = session.get(Atom, dependency.target_atom_id)
                target_version = (
                    session.get(AtomVersion, dependency.target_version_id)
                    if dependency.target_version_id
                    else None
                )
                dependency_payloads.append(
                    {
                        "target_atom_code": target.code if target else None,
                        "target_semver": target_version.semver if target_version else None,
                        "type": dependency.type,
                        "condition": dependency.condition,
                        "status": dependency.status,
                    }
                )
            version_payloads.append(
                {
                    "semver": version.semver,
                    "status": version.status,
                    "statement": version.statement,
                    "scope": version.scope,
                    "content": version.content,
                    "rules": version.rules,
                    "exclusions": version.exclusions,
                    "estimate": version.estimate,
                    "acceptance": version.acceptance,
                    "published_at": _iso(version.published_at),
                    "variants": [
                        {
                            "key": variant.key,
                            "name": variant.name,
                            "type": variant.type,
                            "required": variant.required,
                            "default_value": variant.default_value,
                            "options": variant.options,
                            "rules": variant.rules,
                            "estimate_delta": variant.estimate_delta,
                            "acceptance_delta": variant.acceptance_delta,
                        }
                        for variant in variants
                    ],
                    "dependencies": dependency_payloads,
                }
            )
        current_version = (
            session.get(AtomVersion, atom.current_version_id) if atom.current_version_id else None
        )
        family = session.get(AtomFamily, atom.family_id) if atom.family_id else None
        atom_payloads.append(
            {
                "code": atom.code,
                "name": atom.name,
                "aliases": atom.aliases,
                "tags": atom.tags,
                "owner_id": atom.owner_id,
                "family_code": family.code if family else None,
                "domain": atom.domain,
                "module_path": atom.module_path,
                "reuse_scope": atom.reuse_scope,
                "stability": atom.stability,
                "complexity": atom.complexity,
                "status": atom.status,
                "current_semver": current_version.semver if current_version else None,
                "versions": version_payloads,
            }
        )
    templates = session.exec(
        select(CompositionTemplate).where(CompositionTemplate.tenant_id == tenant_id)
    ).all()
    template_payloads = []
    for template in templates:
        items = session.exec(
            select(CompositionItem)
            .where(CompositionItem.template_id == template.id)
            .order_by(col(CompositionItem.sort_order), col(CompositionItem.id))
        ).all()
        item_payloads = []
        for item in items:
            atom = session.get(Atom, item.atom_id)
            version = session.get(AtomVersion, item.atom_version_id)
            item_payloads.append(
                {
                    "atom_code": atom.code if atom else None,
                    "atom_semver": version.semver if version else None,
                    "group_key": item.group_key,
                    "group_type": item.group_type,
                    "is_default": item.is_default,
                    "variant_config": item.variant_config,
                    "quantity": item.quantity,
                    "sort_order": item.sort_order,
                    "notes": item.notes,
                }
            )
        template_payloads.append(
            {
                "code": template.code,
                "name": template.name,
                "description": template.description,
                "version": template.version,
                "status": template.status,
                "items": item_payloads,
            }
        )
    return {
        "schema": SCHEMA,
        "tenant_code": tenant.code,
        "exported_at": datetime.now(UTC).isoformat(),
        "families": [
            {
                "code": family.code,
                "name": family.name,
                "module_path": family.module_path,
                "description": family.description,
                "status": family.status,
            }
            for family in families
        ],
        "atoms": atom_payloads,
        "templates": template_payloads,
    }
