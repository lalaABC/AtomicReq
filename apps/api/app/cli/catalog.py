"""Export or import the whole atom catalog as a portable JSON bundle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.db import create_all, engine
from app.core.tenancy import init_db
from app.models import Tenant
from app.services import catalog_service


def _tenant(session: Session, code: str, *, create: bool = False) -> Tenant:
    tenant = session.exec(select(Tenant).where(Tenant.code == code)).first()
    if tenant is None and create:
        tenant = Tenant(code=code, name=code, status="active")
        session.add(tenant)
        session.commit()
        session.refresh(tenant)
    if tenant is None:
        raise SystemExit(f"Tenant not found: {code}")
    return tenant


def export_command(args) -> None:
    with Session(engine) as session:
        tenant = _tenant(session, args.tenant_code)
        data = catalog_service.export_catalog(
            session, tenant.id, include_archived=args.include_archived
        )
    output = Path(args.out).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(
        json.dumps(
            {
                "out": str(output),
                "atoms": len(data["atoms"]),
                "families": len(data["families"]),
                "templates": len(data["templates"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def import_command(args) -> None:
    create_all()
    path = Path(args.input).expanduser()
    data = json.loads(path.read_text(encoding="utf-8"))
    with Session(engine) as session:
        init_db(session)
        tenant = _tenant(session, args.tenant_code, create=True)
        actor = Actor(
            user_id="catalog-import",
            tenant_id=tenant.id,
            role="admin",
            name="Catalog Import",
        )
        summary = catalog_service.import_catalog(
            session, actor, data, skip_existing=not args.no_skip_existing
        )
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))


def main() -> None:
    parser = argparse.ArgumentParser(description="Atom catalog export / import")
    sub = parser.add_subparsers(dest="command", required=True)

    export_parser = sub.add_parser("export", help="Export the catalog to JSON")
    export_parser.add_argument("--out", default="var/catalog.json")
    export_parser.add_argument("--tenant-code", default="default")
    export_parser.add_argument("--include-archived", action="store_true")
    export_parser.set_defaults(func=export_command)

    import_parser = sub.add_parser("import", help="Import a catalog JSON bundle")
    import_parser.add_argument("--in", dest="input", required=True)
    import_parser.add_argument("--tenant-code", default="default")
    import_parser.add_argument("--no-skip-existing", action="store_true")
    import_parser.set_defaults(func=import_command)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
