from typing import Any, cast

import pytest
from app.core import tenancy
from app.core.config import Settings, settings
from app.core.db import engine
from app.core.security import hash_password, verify_password
from app.main import app
from app.models import AppUser, Project, ProjectMember
from fastapi.testclient import TestClient
from sqlmodel import Session, select


@pytest.fixture
def demo_settings(monkeypatch):
    # _env_file 是 pydantic-settings 的私有初始化参数，不在 pyright 推导的 __init__ 里。
    config = Settings(
        **cast(dict[str, Any], {"_env_file": None}),
        ENVIRONMENT="local",
        LOCAL_DEMO_ADMIN=True,
    )
    monkeypatch.setattr(tenancy, "settings", config)
    return config


def test_fresh_demo_login_authorizes_admin_and_keeps_member_password_minimum(demo_settings):
    with TestClient(app) as client:
        assert client.get("/api/v1/auth/users").status_code == 401
        login = client.post("/api/v1/auth/login", json={"email": "admin", "password": "admin"})
        assert login.status_code == 200
        client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        identity = client.get("/api/v1/auth/me").json()
        assert identity == login.json()["user"]
        assert (identity["tenant_code"], identity["email"], identity["role"]) == (
            "default",
            "admin",
            "admin",
        )
        assert client.get("/api/v1/auth/users").status_code == 200
        member = {"email": "member@example.invalid", "password": "admin"}
        assert client.post("/api/v1/auth/users", json=member).status_code == 422


def test_legacy_demo_rename_keeps_identity_membership_and_hash_across_restarts(demo_settings):
    # 模拟旧库：历史登录名仍在配置里，init_db 应把它认成演示管理员并改名。
    demo_settings.LEGACY_DEMO_LOGIN = settings.FIRST_SUPERUSER
    with Session(engine) as session:
        tenant = tenancy.ensure_default_tenant(session)
        legacy = AppUser(
            tenant_id=tenant.id,
            email=settings.FIRST_SUPERUSER,
            display_name="原管理员",
            department="演示组",
            hashed_password=hash_password("previous-test-password"),
            role="admin",
            is_superuser=True,
        )
        session.add(legacy)
        session.flush()
        project = Project(tenant_id=tenant.id, code="DEMO", name="演示项目", owner_id=legacy.id)
        session.add(project)
        session.flush()
        member = ProjectMember(tenant_id=tenant.id, project_id=project.id, user_id=legacy.id)
        session.add(member)
        original_id = legacy.id
        session.commit()

        tenancy.init_db(session)
        first_hash = legacy.hashed_password
        tenancy.init_db(session)
        user = session.exec(select(AppUser)).one()
        assert user.id == member.user_id == project.owner_id == original_id
        assert (user.email, user.display_name, user.department) == ("admin", "原管理员", "演示组")
        assert user.role == "admin" and user.is_superuser and user.is_active
        assert user.hashed_password == first_hash and verify_password("admin", first_hash)


@pytest.mark.parametrize("include_legacy", [True, False])
def test_taken_demo_login_preserves_existing_accounts(demo_settings, include_legacy):
    with Session(engine) as session:
        tenant = tenancy.ensure_default_tenant(session)
        account = AppUser(
            tenant_id=tenant.id, email="admin", hashed_password=hash_password("member-password")
        )
        session.add(account)
        logins = {account.email}
        if include_legacy:
            legacy = AppUser(
                tenant_id=tenant.id,
                email=settings.FIRST_SUPERUSER,
                role="admin",
                is_superuser=True,
                hashed_password=hash_password("previous-test-password"),
            )
            session.add(legacy)
            logins.add(legacy.email)
        session.commit()
        with pytest.raises(ValueError, match="演示管理员"):
            tenancy.init_db(session)
        session.rollback()
        assert {user.email for user in session.exec(select(AppUser))} == logins
        assert account.role == "pm" and verify_password("member-password", account.hashed_password)


@pytest.mark.parametrize("environment, enabled", [("production", True), ("local", False)])
def test_non_demo_bootstrap_uses_configured_admin(monkeypatch, demo_settings, environment, enabled):
    monkeypatch.setattr(demo_settings, "ENVIRONMENT", environment)
    monkeypatch.setattr(demo_settings, "LOCAL_DEMO_ADMIN", enabled)
    monkeypatch.setattr(demo_settings, "FIRST_SUPERUSER", "operator@example.invalid")
    monkeypatch.setattr(demo_settings, "FIRST_SUPERUSER_PASSWORD", "operator-test-password")
    with Session(engine) as session:
        tenancy.init_db(session)
        user = session.exec(select(AppUser)).one()
        assert user.email == "operator@example.invalid"
        assert verify_password("operator-test-password", user.hashed_password)
