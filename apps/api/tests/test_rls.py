import os

import pytest
from app.core.db import engine
from app.models import Atom, Tenant
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import DBAPIError
from sqlmodel import Session

RLS_ROLE = "atomicreq_rls_test"
RLS_PASSWORD = "rls-test-password"


def _drop_role() -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE usename = :role AND pid <> pg_backend_pid()"
            ),
            {"role": RLS_ROLE},
        )
        exists = connection.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": RLS_ROLE}
        ).first()
        if exists:
            connection.execute(
                text(f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {RLS_ROLE}")
            )
            connection.execute(
                text(f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {RLS_ROLE}")
            )
            connection.execute(text(f"REVOKE ALL PRIVILEGES ON SCHEMA public FROM {RLS_ROLE}"))
            connection.execute(text(f"DROP ROLE {RLS_ROLE}"))


def test_rls_isolates_tenants_for_non_superuser(client, atom_payload):
    created = client.post("/api/v1/atoms", json=atom_payload)
    assert created.status_code == 200, created.text

    with Session(engine) as session:
        default_tenant = session.execute(
            text("SELECT id FROM tenant WHERE code = 'default'")
        ).scalar_one()
        other_tenant = Tenant(code="tenant-rls", name="RLS 租户")
        session.add(other_tenant)
        session.commit()
        session.refresh(other_tenant)
        other_tenant_id = other_tenant.id
        session.add(
            Atom(
                tenant_id=other_tenant_id,
                code="REQ-RLS-OTHER",
                name="其他租户原子",
            )
        )
        session.commit()

    app_engine = None
    try:
        _drop_role()
        with engine.begin() as connection:
            connection.execute(text(f"CREATE ROLE {RLS_ROLE} LOGIN PASSWORD '{RLS_PASSWORD}'"))
            connection.execute(text(f"GRANT USAGE ON SCHEMA public TO {RLS_ROLE}"))
            connection.execute(
                text(
                    "GRANT SELECT, INSERT, UPDATE, DELETE "
                    f"ON ALL TABLES IN SCHEMA public TO {RLS_ROLE}"
                )
            )
            connection.execute(
                text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {RLS_ROLE}")
            )

        url = make_url(os.environ["DATABASE_URL"]).set(username=RLS_ROLE, password=RLS_PASSWORD)
        app_engine = create_engine(url, pool_pre_ping=True)
        with Session(app_engine) as session:
            assert session.execute(text("SELECT count(*) FROM atom")).scalar_one() == 0

            session.execute(
                text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                {"tenant_id": default_tenant},
            )
            default_codes = [row[0] for row in session.execute(text("SELECT code FROM atom")).all()]
            assert default_codes == ["REQ-TEST-REFUND"]

            session.execute(
                text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                {"tenant_id": other_tenant_id},
            )
            other_codes = [row[0] for row in session.execute(text("SELECT code FROM atom")).all()]
            assert other_codes == ["REQ-RLS-OTHER"]

            session.execute(
                text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
                {"tenant_id": default_tenant},
            )
            with pytest.raises(DBAPIError):
                session.add(
                    Atom(
                        tenant_id=other_tenant_id,
                        code="REQ-RLS-CROSS-WRITE",
                        name="跨租户写入",
                    )
                )
                session.commit()
            session.rollback()
    finally:
        if app_engine is not None:
            app_engine.dispose()
        _drop_role()
