"""Bootstrap the business module tree without touching atom content."""

from __future__ import annotations

import argparse
import json

from sqlmodel import Session, select

from app.core.db import engine
from app.models import Tenant
from app.services import module_service


def _tenant(session: Session, code: str) -> Tenant:
    tenant = session.exec(select(Tenant).where(Tenant.code == code)).first()
    if tenant is None:
        raise SystemExit(f"Tenant not found: {code}")
    return tenant


def bootstrap_command(args) -> None:
    with Session(engine) as session:
        tenant = _tenant(session, args.tenant_code)
        result = module_service.bootstrap_module_tree(session, tenant.id)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Business module tree bootstrap")
    sub = parser.add_subparsers(dest="command", required=True)
    bootstrap = sub.add_parser("bootstrap", help="Create domain roots and lift FAM-V2 modules")
    bootstrap.add_argument("--tenant-code", default="default")
    bootstrap.set_defaults(func=bootstrap_command)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
