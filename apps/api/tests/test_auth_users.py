from app.main import app
from fastapi.testclient import TestClient


def test_admin_creates_user_and_user_can_login(client):
    created = client.post(
        "/api/v1/auth/users",
        json={
            "email": "qa@test.local",
            "display_name": "测试工程师",
            "password": "qa123456",
            "role": "qa",
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["role"] == "qa"

    with TestClient(app) as qa_client:
        login = qa_client.post(
            "/api/v1/auth/login",
            json={"tenant_code": "default", "email": "qa@test.local", "password": "qa123456"},
        )
        assert login.status_code == 200, login.text
        qa_client.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})
        me = qa_client.get("/api/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["role"] == "qa"
        assert me.json()["display_name"] == "测试工程师"


def test_non_admin_cannot_create_user(bd_client):
    response = bd_client.post(
        "/api/v1/auth/users",
        json={
            "email": "blocked@test.local",
            "display_name": "Blocked",
            "password": "blocked123",
            "role": "pm",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ADMIN_REQUIRED"
