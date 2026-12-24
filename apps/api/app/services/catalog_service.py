"""Portable catalog import.

导出侧（export_catalog / SCHEMA）在 catalog_export 中，这里保留导入逻辑并
原样再导出，调用方继续通过 catalog_service 访问。
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.errors import conflict
from app.models import Atom, AtomFamily, AtomVersion, CompositionTemplate
from app.schemas.atom import AtomCreate, AtomVersionCreate, DependencyCreate, VariantOptionCreate
from app.schemas.composition import CompositionItemCreate, CompositionTemplateCreate
from app.services import variant_service
from app.services.atom_dependency_service import add_dependency
from app.services.atom_version_service import create_version, publish_version
from app.services.atom_write_service import create_atom
from app.services.catalog_export import SCHEMA, export_catalog
from app.services.composition_template import create_template

__all__ = ["SCHEMA", "export_catalog", "import_catalog"]


def _ensure_families(
    session: Session, tenant_id: str, items: list[dict[str, Any]]
) -> dict[str, AtomFamily]:
    families: dict[str, AtomFamily] = {}
    for item in items:
        family = session.exec(
            select(AtomFamily).where(
                AtomFamily.tenant_id == tenant_id, AtomFamily.code == item["code"]
            )
        ).first()
        if family is None:
            family = AtomFamily(
                tenant_id=tenant_id,
                code=item["code"],
                name=item.get("name") or item["code"],
                module_path=item.get("module_path") or "未分类",
                description=item.get("description"),
                status=item.get("status") or "active",
            )
            session.add(family)
            session.flush()
        families[item["code"]] = family
    session.commit()
    return families


def _add_variants(
    session: Session,
    actor: Actor,
    version_id: str,
    variants: list[dict[str, Any]],
    summary: dict[str, Any],
) -> None:
    for item in variants:
        try:
            variant_service.add_option(session, actor, version_id, VariantOptionCreate(**item))
        except HTTPException as exc:
            summary["errors"].append(
                {"scope": "variant", "version_id": version_id, "error": exc.detail}
            )


def _import_atoms(
    session: Session,
    actor: Actor,
    items: list[dict[str, Any]],
    families: dict[str, AtomFamily],
    summary: dict[str, Any],
    skip_existing: bool,
) -> tuple[dict[str, Atom], dict[str, dict[str, str]]]:
    atom_by_code: dict[str, Atom] = {}
    version_ids: dict[str, dict[str, str]] = {}
    for item in items:
        code = item["code"]
        existing = session.exec(
            select(Atom).where(Atom.tenant_id == actor.tenant_id, Atom.code == code)
        ).first()
        if existing is not None:
            if not skip_existing:
                raise conflict("CATALOG_ATOM_EXISTS", f"Atom already exists: {code}")
            summary["atoms_skipped"] += 1
            atom_by_code[code] = existing
            versions = session.exec(
                select(AtomVersion).where(AtomVersion.atom_id == existing.id)
            ).all()
            version_ids[code] = {version.semver: version.id for version in versions}
            continue
        versions = item.get("versions") or []
        if not versions:
            summary["errors"].append({"scope": "atom", "code": code, "error": "no versions"})
            continue
        atom, version_map = _create_imported_atom(session, actor, item, families, summary)
        atom_by_code[code] = atom
        version_ids[code] = version_map
    return atom_by_code, version_ids


def _create_imported_atom(
    session: Session,
    actor: Actor,
    item: dict[str, Any],
    families: dict[str, AtomFamily],
    summary: dict[str, Any],
) -> tuple[Atom, dict[str, str]]:
    versions = item["versions"]
    first = versions[0]
    family_code = item.get("family_code")
    family = families.get(family_code) if family_code else None
    atom = create_atom(
        session,
        actor,
        AtomCreate(
            code=item["code"],
            name=item["name"],
            aliases=item.get("aliases") or [],
            tags=item.get("tags") or [],
            owner_id=item.get("owner_id"),
            family_id=family.id if family else None,
            domain=item.get("domain"),
            module_path=item.get("module_path") or "未分类",
            reuse_scope=item.get("reuse_scope") or "generic",
            stability=item.get("stability") or "stable",
            complexity=item.get("complexity") or "medium",
            semver=first["semver"],
            statement=first["statement"],
            scope=first.get("scope") or {},
            content=first.get("content") or {},
            rules=first.get("rules") or [],
            exclusions=first.get("exclusions") or [],
            estimate=first.get("estimate") or {},
            acceptance=first.get("acceptance") or [],
        ),
    )
    summary["atoms_created"] += 1
    current_version_id = atom.current_version_id  # create_atom 必定写入当前版本
    assert current_version_id is not None
    version_map: dict[str, str] = {first["semver"]: current_version_id}
    _add_variants(session, actor, current_version_id, first.get("variants") or [], summary)
    summary["variants_created"] += len(first.get("variants") or [])
    for version_item in versions[1:]:
        version = create_version(
            session,
            actor,
            atom.id,
            AtomVersionCreate(
                semver=version_item["semver"],
                statement=version_item["statement"],
                scope=version_item.get("scope") or {},
                content=version_item.get("content") or {},
                rules=version_item.get("rules") or [],
                exclusions=version_item.get("exclusions") or [],
                estimate=version_item.get("estimate") or {},
                acceptance=version_item.get("acceptance") or [],
            ),
        )
        summary["versions_created"] += 1
        version_map[version_item["semver"]] = version.id
        _add_variants(session, actor, version.id, version_item.get("variants") or [], summary)
        summary["variants_created"] += len(version_item.get("variants") or [])
    for version_item in versions:
        if version_item.get("status") != "published":
            continue
        try:
            publish_version(session, actor, version_map[version_item["semver"]])
        except HTTPException as exc:
            summary["publish_errors"].append(
                {"code": item["code"], "semver": version_item["semver"], "error": exc.detail}
            )
    current_id = version_map.get(item.get("current_semver") or versions[-1]["semver"])
    if current_id:
        atom.current_version_id = current_id
        exported = item.get("status") or atom.status
        atom.status = (
            exported
            if exported in {"archived", "deprecated"}
            else ("published" if any(v.get("status") == "published" for v in versions) else "draft")
        )
        session.add(atom)
        session.commit()
    return atom, version_map


def _import_dependencies(
    session: Session,
    actor: Actor,
    items: list[dict[str, Any]],
    atoms: dict[str, Atom],
    versions: dict[str, dict[str, str]],
    summary: dict[str, Any],
) -> None:
    for item in items:
        atom = atoms.get(item["code"])
        if atom is None:
            continue
        for version_item in item.get("versions") or []:
            source_id = versions.get(item["code"], {}).get(version_item["semver"])
            if source_id is None:
                continue
            for dependency in version_item.get("dependencies") or []:
                target_code = dependency.get("target_atom_code")
                target = atoms.get(target_code)
                if target is None:
                    summary["errors"].append(
                        {
                            "scope": "dependency",
                            "code": item["code"],
                            "error": f"missing target atom: {target_code}",
                        }
                    )
                    continue
                target_version_id = (
                    versions.get(target_code, {}).get(dependency.get("target_semver"))
                    if dependency.get("target_semver")
                    else None
                )
                try:
                    add_dependency(
                        session,
                        actor,
                        atom.id,
                        DependencyCreate(
                            source_version_id=source_id,
                            target_atom_id=target.id,
                            target_version_id=target_version_id,
                            type=dependency.get("type") or "required",
                            condition=dependency.get("condition"),
                        ),
                    )
                    summary["dependencies_created"] += 1
                except HTTPException as exc:
                    summary["errors"].append(
                        {"scope": "dependency", "code": item["code"], "error": exc.detail}
                    )


def _import_templates(
    session: Session,
    actor: Actor,
    items: list[dict[str, Any]],
    atoms: dict[str, Atom],
    versions: dict[str, dict[str, str]],
    summary: dict[str, Any],
) -> None:
    for item in items:
        existing = session.exec(
            select(CompositionTemplate).where(
                CompositionTemplate.tenant_id == actor.tenant_id,
                CompositionTemplate.code == item["code"],
            )
        ).first()
        if existing is not None:
            summary["templates_skipped"] += 1
            continue
        entries: list[CompositionItemCreate] = []
        for row in item.get("items") or []:
            atom_code = row.get("atom_code")
            if atom_code not in atoms:
                continue
            atom_version_id = versions.get(atom_code, {}).get(row.get("atom_semver"))
            if atom_version_id is None:
                continue
            entries.append(
                CompositionItemCreate(
                    atom_version_id=atom_version_id,
                    group_key=row.get("group_key") or "default",
                    group_type=row.get("group_type") or "required",
                    is_default=bool(row.get("is_default")),
                    variant_config=row.get("variant_config") or {},
                    quantity=row.get("quantity") or 1,
                    sort_order=row.get("sort_order") or 0,
                    notes=row.get("notes"),
                )
            )
        try:
            create_template(
                session,
                actor,
                CompositionTemplateCreate(
                    code=item["code"],
                    name=item["name"],
                    description=item.get("description"),
                    version=item.get("version") or "1.0.0",
                    status=item.get("status") or "active",
                    items=entries,
                ),
            )
            summary["templates_created"] += 1
        except HTTPException as exc:
            summary["errors"].append(
                {"scope": "template", "code": item["code"], "error": exc.detail}
            )


def import_catalog(
    session: Session,
    actor: Actor,
    data: dict[str, Any],
    *,
    skip_existing: bool = True,
) -> dict[str, Any]:
    if data.get("schema") != SCHEMA:
        raise conflict("CATALOG_SCHEMA", f"Unsupported catalog schema: {data.get('schema')}")
    summary: dict[str, Any] = {
        "atoms_created": 0,
        "atoms_skipped": 0,
        "versions_created": 0,
        "variants_created": 0,
        "dependencies_created": 0,
        "templates_created": 0,
        "templates_skipped": 0,
        "publish_errors": [],
        "errors": [],
    }
    families = _ensure_families(session, actor.tenant_id, data.get("families", []))
    atom_items = data.get("atoms", [])
    atom_by_code, version_ids = _import_atoms(
        session, actor, atom_items, families, summary, skip_existing
    )
    _import_dependencies(session, actor, atom_items, atom_by_code, version_ids, summary)
    _import_templates(
        session,
        actor,
        data.get("templates", []),
        atom_by_code,
        version_ids,
        summary,
    )
    from app.services.search_service_reindex import reindex_all

    reindex_all(session)
    return summary
