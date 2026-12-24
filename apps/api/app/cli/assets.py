"""Seed reusable business rules and processes."""

from __future__ import annotations

import argparse
import json

from sqlmodel import Session, select

from app.core.db import engine
from app.models import Tenant
from app.services import asset_seed_service


def _tenant(session: Session, code: str) -> Tenant:
    tenant = session.exec(select(Tenant).where(Tenant.code == code)).first()
    if tenant is None:
        raise SystemExit(f"Tenant not found: {code}")
    return tenant


def seed_command(args) -> None:
    with Session(engine) as session:
        tenant = _tenant(session, args.tenant_code)
        tenant_id = tenant.id
        rules = asset_seed_service.ensure_default_rules(session, tenant_id)
        processes = asset_seed_service.ensure_default_processes(session, tenant_id)
    print(
        json.dumps(
            {"tenant_id": tenant_id, "rules": rules, "processes": processes},
            ensure_ascii=False,
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Business rule/process assets")
    sub = parser.add_subparsers(dest="command", required=True)
    seed = sub.add_parser("seed", help="Create default rules and processes")
    seed.add_argument("--tenant-code", default="default")
    seed.set_defaults(func=seed_command)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
