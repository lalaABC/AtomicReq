"""管理员重置成员密码的契约测试。

覆盖的契约：
- 管理员 POST /auth/users/{user_id}/reset-password → 200
- 被重置成员的旧令牌立即失效 → 401
- 旧密码无法再登录，新密码可登录
- 非管理员 → 403（ADMIN_REQUIRED）
- 跨租户用户 → 404（NOT_FOUND），且其密码不被改动
- 密码过短 → 422
- 本改动之前签发（不含 pwd 指纹 claim）的旧令牌仍然有效 —— 向后兼容
"""

from datetime import UTC, datetime, timedelta

import jwt
from app.core.config import settings
from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import AppUser, AuditEvent, Tenant
from fastapi.testclient import TestClient
from sqlmodel import Session, select

RESET_URL = "/api/v1/auth/users/{user_id}/reset-password"


def _create_member(client: TestClient, email: str, password: str = "oldpass123") -> str:
    created = client.post(
        "/api/v1/auth/users",
        json={
            "email": email,
            "display_name": "被重置成员",
            "password": password,
            "role": "pm",
        },
    )
    assert created.status_code == 200, created.text
    return created.json()["id"]


def _login(test_client: TestClient, email: str, password: str, tenant_code: str = "default"):
    return test_client.post(
        "/api/v1/auth/login",
        json={"tenant_code": tenant_code, "email": email, "password": password},
    )


def test_admin_resets_password_and_member_old_token_is_rejected_immediately(client):
    """管理员重置成功 → 成员旧令牌 401 → 旧密码登录失败 → 新密码登录成功。"""
    target_id = _create_member(client, "reset-target@test.local")

    with TestClient(app) as member_client:
        login = _login(member_client, "reset-target@test.local", "oldpass123")
        assert login.status_code == 200, login.text
        member_client.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})
        assert member_client.get("/api/v1/auth/me").status_code == 200

        reset = client.post(
            RESET_URL.format(user_id=target_id), json={"new_password": "newpass123"}
        )
        assert reset.status_code == 200, reset.text
        assert reset.json()["id"] == target_id
        assert reset.json()["password_reset"] is True

        # 旧令牌立即失效
        stale = member_client.get("/api/v1/auth/me")
        assert stale.status_code == 401, stale.text

        # 旧密码不能再登录
        old_login = _login(member_client, "reset-target@test.local", "oldpass123")
        assert old_login.status_code == 401, old_login.text

        # 新密码可以登录，且新令牌可用
        new_login = _login(member_client, "reset-target@test.local", "newpass123")
        assert new_login.status_code == 200, new_login.text
        member_client.headers.update(
            {"Authorization": f"Bearer {new_login.json()['access_token']}"}
        )
        assert member_client.get("/api/v1/auth/me").status_code == 200

    # 管理员自己的令牌不受影响
    assert client.get("/api/v1/auth/me").status_code == 200


def test_reset_password_records_audit_event(client):
    """重置密码要留下审计事件（与 main 其它写操作的惯例一致）。"""
    target_id = _create_member(client, "audit-target@test.local")
    reset = client.post(RESET_URL.format(user_id=target_id), json={"new_password": "newpass123"})
    assert reset.status_code == 200, reset.text

    with Session(engine) as session:
        events = session.exec(
            select(AuditEvent).where(
                AuditEvent.object_type == "app_user",
                AuditEvent.object_id == target_id,
                AuditEvent.action == "password_reset",
            )
        ).all()
    assert len(events) == 1, events


def test_non_admin_cannot_reset_password(client, bd_client):
    """非管理员重置密码 → 403。"""
    target_id = _create_member(client, "reset-guard@test.local")
    response = bd_client.post(
        RESET_URL.format(user_id=target_id), json={"new_password": "hacked12345"}
    )
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "ADMIN_REQUIRED"


def test_reset_password_for_user_of_other_tenant_returns_404(client):
    """跨租户重置 → 404，且不得改动对方租户的密码。"""
    with Session(engine) as session:
        tenant = Tenant(code="other-tenant", name="其他租户", status="active")
        session.add(tenant)
        session.flush()
        outsider = AppUser(
            tenant_id=tenant.id,
            email="outsider@test.local",
            display_name="外部用户",
            hashed_password=hash_password("outsider123"),
            role="pm",
        )
        session.add(outsider)
        session.commit()
        outsider_id = outsider.id

    response = client.post(
        RESET_URL.format(user_id=outsider_id), json={"new_password": "newpass123"}
    )
    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "NOT_FOUND"

    # 对方的密码没有被改动
    with TestClient(app) as outsider_client:
        still_old = _login(
            outsider_client, "outsider@test.local", "outsider123", tenant_code="other-tenant"
        )
        assert still_old.status_code == 200, still_old.text


def test_reset_password_rejects_short_password(client):
    """密码少于 8 位 → 422（与前端文案「至少 8 位」一致）。"""
    target_id = _create_member(client, "short-pwd@test.local")
    response = client.post(RESET_URL.format(user_id=target_id), json={"new_password": "short"})
    assert response.status_code == 422, response.text


def test_legacy_token_without_password_fingerprint_claim_is_still_accepted(client):
    """向后兼容：本改动之前签发的令牌（无 pwd claim）仍然有效。"""
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        admin = session.exec(
            select(AppUser).where(
                AppUser.tenant_id == tenant.id,
                AppUser.email == settings.FIRST_SUPERUSER,
            )
        ).first()
        assert admin is not None
        legacy_token = jwt.encode(
            {
                "sub": admin.id,
                "tenant_id": tenant.id,
                "role": admin.role,
                "exp": datetime.now(UTC) + timedelta(minutes=30),
            },
            settings.SECRET_KEY,
            algorithm="HS256",
        )

    with TestClient(app) as legacy_client:
        legacy_client.headers.update({"Authorization": f"Bearer {legacy_token}"})
        response = legacy_client.get("/api/v1/auth/me")
        assert response.status_code == 200, response.text
