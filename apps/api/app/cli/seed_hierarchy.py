"""CLI to idempotently seed L1 Industry Solutions and L2 Module Variants."""

from __future__ import annotations

import argparse
import json

from sqlmodel import Session, select

from app.core.db import create_all, engine
from app.core.tenancy import ensure_default_tenant
from app.models import Tenant
from app.services import asset_seed_hierarchy


def _resolve_tenant(session: Session, code: str) -> Tenant:
    tenant = session.exec(select(Tenant).where(Tenant.code == code)).first()
    if tenant is None:
        if code == "default":
            return ensure_default_tenant(session)
        raise SystemExit(f"Tenant not found: {code}")
    return tenant


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Idempotently seed 3 L1 Industry Solutions and L2 Module Variants"
    )
    parser.add_argument("--tenant-code", default="default", help="Target tenant code")
    args = parser.parse_args()

    create_all()
    with Session(engine) as session:
        tenant = _resolve_tenant(session, args.tenant_code)
        result = asset_seed_hierarchy.seed_asset_hierarchy(session, tenant.id)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
