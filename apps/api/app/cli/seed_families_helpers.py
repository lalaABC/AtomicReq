"""Seeding helpers for atom families and composition templates."""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.taxonomy import FAMILIES, family_code_for_module
from app.models import Atom, AtomFamily, CompositionTemplate
from app.schemas.composition import (
    CompositionItemCreate,
    CompositionTemplateCreate,
    FamilyCreate,
)
from app.services import family_service
from app.services.atom_version_service import latest_published_version
from app.services.composition_template import create_template


def seed_families(
    session: Session, tenant_id: str, actor: Actor, summary: dict[str, Any]
) -> dict[str, AtomFamily]:
    family_by_code: dict[str, AtomFamily] = {}
    for code, name, module_path, description in FAMILIES:
        family = session.exec(
            select(AtomFamily).where(AtomFamily.tenant_id == tenant_id, AtomFamily.code == code)
        ).first()
        if family is None:
            family = family_service.create_family(
                session,
                actor,
                FamilyCreate(
                    code=code,
                    name=name,
                    module_path=module_path,
                    description=description,
                ),
            )
            summary["families_created"] += 1
        else:
            summary["families_existing"] += 1
        family_by_code[code] = family
    return family_by_code


def assign_atoms(
    session: Session,
    tenant_id: str,
    family_by_code: dict[str, AtomFamily],
    summary: dict[str, Any],
) -> None:
    atoms = session.exec(select(Atom).where(Atom.tenant_id == tenant_id)).all()
    for atom in atoms:
        family = family_by_code[family_code_for_module(atom.module_path)]
        changed = False
        if atom.family_id != family.id:
            atom.family_id = family.id
            summary["atoms_assigned"] += 1
            changed = True
        if not atom.tags:
            short_aliases = [str(alias) for alias in (atom.aliases or []) if len(str(alias)) <= 8][
                :3
            ]
            atom.tags = [family.name, *short_aliases]
            changed = True
        if changed:
            session.add(atom)
    session.commit()


def _template_items(
    session: Session, tenant_id: str, spec: dict[str, Any]
) -> list[CompositionItemCreate]:
    items = []
    for sort_order, (atom_code, group_type, group_key, is_default) in enumerate(
        spec["items"], start=1
    ):
        atom = session.exec(
            select(Atom).where(Atom.tenant_id == tenant_id, Atom.code == atom_code)
        ).first()
        if atom is None:
            continue
        version = latest_published_version(session, atom.id)
        if version is None:
            continue
        items.append(
            CompositionItemCreate(
                atom_version_id=version.id,
                group_key=group_key,
                group_type=group_type,
                is_default=is_default,
                sort_order=sort_order,
            )
        )
    return items


def seed_templates(
    session: Session,
    tenant_id: str,
    actor: Actor,
    templates: list[dict[str, Any]],
    summary: dict[str, Any],
) -> None:
    for spec in templates:
        existing = session.exec(
            select(CompositionTemplate).where(
                CompositionTemplate.tenant_id == tenant_id,
                CompositionTemplate.code == spec["code"],
            )
        ).first()
        if existing is not None:
            summary["templates_existing"] += 1
            continue
        create_template(
            session,
            actor,
            CompositionTemplateCreate(
                code=spec["code"],
                name=spec["name"],
                description=spec["description"],
                items=_template_items(session, tenant_id, spec),
            ),
        )
        summary["templates_created"] += 1
