from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import AppUser, Tenant
from fastapi.testclient import TestClient
from sqlmodel import Session


def _payload(code: str, statement: str) -> dict:
    return {
        "code": code,
        "name": "租户隔离测试",
        "statement": statement,
        "module_path": "测试/隔离",
        "scope": {"terminals": ["小程序"], "roles": ["用户"]},
        "rules": ["测试规则"],
        "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 1, "test": 1},
        "acceptance": [{"scenario": "隔离", "given": "同租户", "when": "查询", "then": "可见"}],
    }


def _login(client: TestClient, email: str, password: str) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"tenant_code": "tenant-b", "email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    client.headers.update({"Authorization": f"Bearer {response.json()['access_token']}"})


def test_tenants_are_isolated_even_with_same_atom_code(client):
    with Session(engine) as session:
        tenant = Tenant(code="tenant-b", name="租户 B")
        session.add(tenant)
        session.flush()
        session.add(
            AppUser(
                tenant_id=tenant.id,
                email="admin@tenant-b.local",
                display_name="租户 B 管理员",
                hashed_password=hash_password("b123456"),
                role="admin",
            )
        )
        session.commit()

    with TestClient(app) as tenant_b:
        _login(tenant_b, "admin@tenant-b.local", "b123456")

        atom_a = client.post("/api/v1/atoms", json=_payload("REQ-SAME", "租户 A 的隔离测试需求"))
        atom_b = tenant_b.post("/api/v1/atoms", json=_payload("REQ-SAME", "租户 B 的隔离测试需求"))
        assert atom_a.status_code == 200, atom_a.text
        assert atom_b.status_code == 200, atom_b.text
        version_a = atom_a.json()["current_version"]["id"]
        version_b = atom_b.json()["current_version"]["id"]
        assert client.post(f"/api/v1/atoms/versions/{version_a}/publish").status_code == 200
        assert tenant_b.post(f"/api/v1/atoms/versions/{version_b}/publish").status_code == 200

        search_a = client.get("/api/v1/atoms/search", params={"q": "隔离测试"})
        search_b = tenant_b.get("/api/v1/atoms/search", params={"q": "隔离测试"})
        assert search_a.status_code == 200
        assert search_b.status_code == 200
        assert [item["atom_id"] for item in search_a.json()["items"]] == [atom_a.json()["id"]]
        assert [item["atom_id"] for item in search_b.json()["items"]] == [atom_b.json()["id"]]

        cross_read = client.get(f"/api/v1/atoms/{atom_b.json()['id']}")
        assert cross_read.status_code == 404
