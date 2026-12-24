from app.core.db import engine
from app.models import Tenant
from app.services import module_service
from sqlmodel import Session, select


def _module_payload(code: str, name: str, **extra) -> dict:
    payload = {
        "code": code,
        "name": name,
        "module_path": name,
        "kind": "business_module",
        "is_navigable": True,
    }
    payload.update(extra)
    return payload


def test_module_tree_crud(client):
    root = client.post(
        "/api/v1/modules",
        json=_module_payload("MOD-TEST-TRADE", "测试交易"),
    )
    assert root.status_code == 200, root.text
    root_row = root.json()

    child = client.post(
        "/api/v1/modules",
        json=_module_payload(
            "MOD-TEST-ORDER",
            "测试订单",
            parent_id=root_row["id"],
        ),
    )
    assert child.status_code == 200, child.text
    child_row = child.json()
    assert child_row["parent_id"] == root_row["id"]
    assert child_row["path"] == "测试交易/测试订单"

    tree = client.get("/api/v1/modules/tree")
    assert tree.status_code == 200, tree.text
    roots = {row["id"]: row for row in tree.json()}
    assert root_row["id"] in roots
    assert [row["id"] for row in roots[root_row["id"]]["children"]] == [child_row["id"]]

    atom = client.post(
        "/api/v1/atoms",
        json={
            "code": "REQ-MODULE-TEST",
            "name": "模块归属测试",
            "statement": "原子归属到业务模块",
            "module_id": child_row["id"],
            "estimate": {"backend": 1},
            "acceptance": [{"scenario": "模块", "then": "可见"}],
        },
    )
    assert atom.status_code == 200, atom.text
    detail = client.get(f"/api/v1/atoms/{atom.json()['id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["module_id"] == child_row["id"]

    updated = client.patch(
        f"/api/v1/modules/{child_row['id']}",
        json={"owner_team": "交易组", "sort_order": 3},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["owner_team"] == "交易组"
    assert updated.json()["sort_order"] == 3


def test_bootstrap_module_tree_is_idempotent(client):
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        first = module_service.bootstrap_module_tree(session, tenant.id)
        second = module_service.bootstrap_module_tree(session, tenant.id)
    assert first["roots"] == 10
    assert second["roots"] == 10
    assert second["roots_existing"] == 10
    assert second.get("roots_created", 0) == 0
