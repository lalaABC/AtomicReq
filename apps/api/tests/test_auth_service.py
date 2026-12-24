"""auth 数据访问下沉 auth_service 后的契约测试。

覆盖的契约：
- 登录只接受 active 租户 + active 用户（租户停用/用户停用/密码错误 → 401）
- 登录成功会持久化 last_login_at（record_login 的事务边界）
- me 依赖令牌校验，伪造令牌 → 401
- list_tenant_users 的 department / unassigned 过滤
- create_user 重复邮箱 → 409 USER_EMAIL_EXISTS
"""

from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import AppUser, Tenant
from fastapi.testclient import TestClient
from sqlmodel import Session, select


def _mk_user(email: str, *, active: bool = True, department: str | None = None) -> AppUser:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        user = AppUser(
            tenant_id=tenant.id,
            email=email,
            display_name="成员",
            hashed_password=hash_password("passw0rd"),
            role="pm",
            department=department,
            is_active=active,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return user


def test_login_rejects_inactive_tenant():
    """非 active 租户登录 → 401（find_active_tenant 过滤 status）。"""
    with Session(engine) as session:
        sleepy = Tenant(code="sleepy", name="停用租户", status="disabled")
        session.add(sleepy)
        session.flush()
        session.add(
            AppUser(
                tenant_id=sleepy.id,
                email="sleepy@example.com",
                display_name="用户",
                hashed_password=hash_password("passw0rd"),
                role="pm",
            )
        )
        session.commit()

    with TestClient(app) as c:
        r = c.post(
            "/api/v1/auth/login",
            json={"tenant_code": "sleepy", "email": "sleepy@example.com", "password": "passw0rd"},
        )
    assert r.status_code == 401, r.text
    assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_login_rejects_deactivated_user(client):
    """is_active=False 的用户登录 → 401（find_active_user 过滤）。"""
    _mk_user("gone@example.com", active=False)
    r = client.post(
        "/api/v1/auth/login",
        json={"tenant_code": "default", "email": "gone@example.com", "password": "passw0rd"},
    )
    assert r.status_code == 401, r.text
    assert r.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_login_rejects_wrong_password(client):
    """密码错误 → 401（verify_password 仍在路由层把关）。"""
    _mk_user("wrongpw@example.com")
    r = client.post(
        "/api/v1/auth/login",
        json={"tenant_code": "default", "email": "wrongpw@example.com", "password": "nope-nope"},
    )
    assert r.status_code == 401, r.text


def test_login_persists_last_login_at(client):
    """登录成功后 last_login_at 落库（record_login 提交边界）。"""
    user = _mk_user("stamp@example.com")
    assert user.last_login_at is None
    r = client.post(
        "/api/v1/auth/login",
        json={"tenant_code": "default", "email": "stamp@example.com", "password": "passw0rd"},
    )
    assert r.status_code == 200, r.text
    with Session(engine) as session:
        row = session.get(AppUser, user.id)
        assert row is not None and row.last_login_at is not None


def test_me_rejects_forged_token(client):
    """伪造令牌访问 /me → 401（token 校验契约）。"""
    c = TestClient(client.app)
    c.headers.update({"Authorization": "Bearer not-a-real-token"})
    r = c.get("/api/v1/auth/me")
    assert r.status_code == 401, r.text


def test_list_tenant_users_department_and_unassigned_filters(client):
    """list_tenant_users：按部门过滤与 unassigned（部门为空）过滤。

    client 夹具同时保证 app 已启动、default 租户已就绪。
    """
    _mk_user("dept-a@example.com", department="交付一部")
    _mk_user("dept-b@example.com", department="交付二部")
    _mk_user("no-dept@example.com", department=None)
    from app.services import auth_service

    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        emails = {
            u.email
            for u in auth_service.list_tenant_users(session, tenant.id, department="交付一部")
        }
        assert emails == {"dept-a@example.com"}
        unassigned = {
            u.email for u in auth_service.list_tenant_users(session, tenant.id, unassigned=True)
        }
        assert "no-dept@example.com" in unassigned
        assert "dept-a@example.com" not in unassigned
        everyone = {u.email for u in auth_service.list_tenant_users(session, tenant.id)}
        assert {"dept-a@example.com", "dept-b@example.com", "no-dept@example.com"} <= everyone


def test_create_user_duplicate_email_conflicts(client):
    """同租户重复邮箱创建 → 409 USER_EMAIL_EXISTS。"""
    payload = {
        "email": "dup@example.com",
        "display_name": "第一次",
        "password": "passw0rd",
        "role": "qa",
    }
    first = client.post("/api/v1/auth/users", json=payload)
    assert first.status_code == 200, first.text
    second = client.post("/api/v1/auth/users", json={**payload, "display_name": "第二次"})
    assert second.status_code == 409, second.text
    assert second.json()["error"]["code"] == "USER_EMAIL_EXISTS"
