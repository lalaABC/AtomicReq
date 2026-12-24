# ruff: noqa: E501
"""Seed the foundational, cross-industry generic atom library.

Run: uv run python -m app.cli.seed_generic
"""

from __future__ import annotations

import json

from sqlmodel import Session, select

from app.cli.seed_generic_auth import AUTH_ATOMS
from app.cli.seed_generic_content import CONTENT_ATOMS
from app.cli.seed_generic_enterprise import ENTERPRISE_ATOMS
from app.cli.seed_generic_industry import INDUSTRY_ATOMS
from app.cli.seed_generic_permissions import PERMISSION_ATOMS
from app.cli.seed_generic_trade import TRADE_ATOMS
from app.cli.seed_static_display import STATIC_DISPLAY_ATOMS
from app.core.actor import Actor
from app.core.db import create_all, engine
from app.core.taxonomy import family_code_for_module
from app.core.tenancy import ensure_default_tenant, init_db
from app.models import Atom
from app.schemas.atom import AtomCreate, VariantOptionCreate
from app.services import family_service, variant_service
from app.services.atom_version_service import publish_version
from app.services.atom_write_service import create_atom

ACTOR = Actor(user_id="generic-seed", tenant_id="", role="admin", name="Generic Seed")

# Acceptance tuple: (scenario, given, when, then, category)
GENERIC_ATOMS: list[dict] = [
    *AUTH_ATOMS,
    *PERMISSION_ATOMS,
    *CONTENT_ATOMS,
    *TRADE_ATOMS,
    *ENTERPRISE_ATOMS,
    *INDUSTRY_ATOMS,
]


def _to_create(item: dict) -> AtomCreate:
    return AtomCreate(
        code=item["code"],
        name=item["name"],
        aliases=item.get("aliases", []),
        module_path=item["module"],
        domain="通用",
        statement=item["statement"],
        scope={"terminals": item.get("terminals", []), "roles": item.get("roles", [])},
        rules=item.get("rules", []),
        exclusions=item.get("exclusions", []),
        estimate=item.get("estimate", {}),
        acceptance=[
            {
                "scenario": row[0],
                "given": row[1],
                "when": row[2],
                "then": row[3],
                "category": row[4],
            }
            for row in item.get("acceptance", [])
        ],
    )


def seed() -> dict:
    create_all()
    summary = {"created": 0, "existing": 0, "published": 0, "by_module": {}}
    with Session(engine) as session:
        init_db(session)
        tenant = ensure_default_tenant(session)
        global ACTOR
        ACTOR = Actor(
            user_id="generic-seed", tenant_id=tenant.id, role="admin", name="Generic Seed"
        )
        families = family_service.ensure_families(session, ACTOR)
        for item in [*GENERIC_ATOMS, *STATIC_DISPLAY_ATOMS]:
            existing = session.exec(
                select(Atom).where(Atom.tenant_id == ACTOR.tenant_id, Atom.code == item["code"])
            ).first()
            if existing:
                summary["existing"] += 1
                continue
            atom = create_atom(session, ACTOR, _to_create(item))
            family = families[family_code_for_module(item["module"])]
            atom.family_id = family.id
            if not atom.tags:
                atom.tags = [
                    family.name,
                    *[str(alias) for alias in item.get("aliases", []) if len(str(alias)) <= 8][:3],
                ]
            session.add(atom)
            session.commit()
            version_id = atom.current_version_id
            variant = item.get("variant")
            if variant and version_id:
                variant_service.add_option(
                    session,
                    ACTOR,
                    version_id,
                    VariantOptionCreate(
                        key=variant["key"],
                        name=variant["name"],
                        type=variant.get("type", "single_select"),
                        options=variant.get("options", []),
                        default_value=variant.get("default_value"),
                        estimate_delta=variant.get("estimate_delta", {}),
                    ),
                )
            if version_id:
                publish_version(session, ACTOR, version_id)
                summary["published"] += 1
            summary["created"] += 1
            module = item["module"]
            summary["by_module"][module] = summary["by_module"].get(module, 0) + 1
    return summary


def main() -> None:
    print(json.dumps(seed(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
