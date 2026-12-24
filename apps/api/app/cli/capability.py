"""Seed capability templates and propose atom bindings (Phase 1, additive only)."""

from __future__ import annotations

import argparse
import json

from sqlmodel import Session, col, select

from app.core.db import engine
from app.models import Atom, AtomCapabilityBinding, CapabilityTemplate, Tenant
from app.services.capability_bindings import reset_bindings
from app.services.capability_proposals import propose_bindings_for_atoms
from app.services.capability_templates import ensure_default_templates
from app.services.search_service_reindex import reindex_all


def _tenant(session: Session, code: str) -> Tenant:
    tenant = session.exec(select(Tenant).where(Tenant.code == code)).first()
    if tenant is None:
        raise SystemExit(f"Tenant not found: {code}")
    return tenant


def seed_command(args) -> None:
    with Session(engine) as session:
        tenant = _tenant(session, args.tenant_code)
        counts = ensure_default_templates(session, tenant.id)
        templates = session.exec(
            select(CapabilityTemplate).where(CapabilityTemplate.tenant_id == tenant.id)
        ).all()
        payload = {
            "tenant_id": tenant.id,
            "created": counts["created"],
            "existing": counts["existing"],
            "templates": [
                {
                    "id": row.id,
                    "code": row.code,
                    "name": row.name,
                    "action_key": row.action_key,
                    "status": row.status,
                }
                for row in templates
            ],
        }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def propose_command(args) -> None:
    with Session(engine) as session:
        tenant = _tenant(session, args.tenant_code)
        reset_count = 0
        if args.reset and not args.dry_run:
            reset_count = reset_bindings(session, tenant.id)
        result = propose_bindings_for_atoms(session, tenant.id, commit=not args.dry_run)
        reindexed = 0
        if not args.dry_run:
            reindexed = reindex_all(session)
        total_atoms = session.exec(
            select(Atom).where(
                Atom.tenant_id == tenant.id,
                col(Atom.code).like("REQ-V2-%"),
            )
        ).all()
        total_bindings = session.exec(
            select(AtomCapabilityBinding).where(AtomCapabilityBinding.tenant_id == tenant.id)
        ).all()
        payload = {
            **result,
            "dry_run": args.dry_run,
            "reset_count": reset_count,
            "reindexed": reindexed,
            "tenant_id": tenant.id,
            "v2_atoms": len(total_atoms),
            "total_bindings": len(total_bindings),
        }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Capability template bootstrap")
    sub = parser.add_subparsers(dest="command", required=True)

    seed_parser = sub.add_parser("seed", help="Create the five initial templates")
    seed_parser.add_argument("--tenant-code", default="default")
    seed_parser.set_defaults(func=seed_command)

    propose_parser = sub.add_parser(
        "propose-bindings",
        help="Propose bindings for REQ-V2-* atoms (never auto-confirms)",
    )
    propose_parser.add_argument("--tenant-code", default="default")
    propose_parser.add_argument("--dry-run", action="store_true")
    propose_parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete existing binding candidates before re-proposing (metadata only)",
    )
    propose_parser.set_defaults(func=propose_command)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
