import pytest
from app.core.db import engine
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlmodel import Session


def _atom(code: str, name: str, statement: str, **extra) -> dict:
    payload = {
        "code": code,
        "name": name,
        "statement": statement,
        "module_path": "测试/治理",
        "scope": {"terminals": ["小程序"], "roles": ["用户"]},
        "rules": ["测试规则"],
        "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 2, "test": 1},
        "acceptance": [{"scenario": f"{name}主流程", "then": "成功"}],
    }
    payload.update(extra)
    return payload


def _publish(client, payload: dict):
    created = client.post("/api/v1/atoms", json=payload)
    assert created.status_code == 200, created.text
    atom = created.json()
    version_id = atom["current_version"]["id"]
    published = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 200, published.text
    return atom, version_id


def test_compare_versions_reports_statement_rules_and_estimate(client):
    atom, v1 = _publish(client, _atom("REQ-DIFF", "版本对比", "第一版描述"))
    v2 = client.post(
        f"/api/v1/atoms/{atom['id']}/versions",
        json={
            "semver": "1.1.0",
            "statement": "第二版描述",
            "scope": {"terminals": ["小程序"], "roles": ["用户"]},
            "rules": ["测试规则", "新增规则"],
            "exclusions": [],
            "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 5, "test": 1},
            "acceptance": [{"scenario": "第二版", "then": "成功"}],
        },
    )
    assert v2.status_code == 200, v2.text
    diff = client.get(
        f"/api/v1/atoms/{atom['id']}/compare",
        params={"left_version_id": v1, "right_version_id": v2.json()["id"]},
    )
    assert diff.status_code == 200, diff.text
    body = diff.json()
    assert "statement" in body["changed_fields"]
    assert body["lists"]["rules"]["added"] == ["新增规则"]
    assert body["estimate"]["backend"] == {"left": 2, "right": 5}


def test_variant_option_update_and_delete_on_draft(client):
    created = client.post(
        "/api/v1/atoms",
        json=_atom(
            "REQ-VAR-CRUD",
            "变体 CRUD",
            "变体 CRUD",
            variant={
                "key": "mode",
                "name": "模式",
                "options": ["A", "B"],
                "default_value": "A",
                "estimate_delta": {"backend": 1},
            },
        ),
    )
    assert created.status_code == 200, created.text
    atom = created.json()
    option = atom["variant_options"][0]
    updated = client.patch(
        f"/api/v1/atoms/variant-options/{option['id']}",
        json={"name": "模式（改）", "estimate_delta": {"backend": 2}},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["estimate_delta"]["backend"] == 2.0
    removed = client.delete(f"/api/v1/atoms/variant-options/{option['id']}")
    assert removed.status_code == 200


def test_dependency_create_list_delete(client):
    atom_a, version_a = _publish(client, _atom("REQ-GOV-A", "退款", "退款"))
    atom_b, version_b = _publish(client, _atom("REQ-GOV-B", "支付", "支付"))
    created = client.post(
        f"/api/v1/atoms/{atom_a['id']}/dependencies",
        json={
            "source_version_id": version_a,
            "target_atom_id": atom_b["id"],
            "target_version_id": version_b,
            "type": "required",
        },
    )
    assert created.status_code == 200, created.text
    dependency_id = created.json()["id"]
    listed = client.get(f"/api/v1/atoms/{atom_a['id']}/dependencies")
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [dependency_id]
    deleted = client.delete(f"/api/v1/atoms/dependencies/{dependency_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/atoms/{atom_a['id']}/dependencies").json() == []


def test_database_trigger_blocks_published_version_update(client):
    atom, version_id = _publish(client, _atom("REQ-GUARD", "不可变版本", "发布后不可改"))
    with Session(engine) as session:
        with pytest.raises(DBAPIError) as exc:
            session.execute(
                text("UPDATE atom_version SET statement = '被直接 SQL 篡改' WHERE id = :id"),
                {"id": version_id},
            )
            session.commit()
        session.rollback()
    assert "immutable" in str(exc.value)


def test_database_check_constraints_reject_invalid_enum_values(client):
    atom, _version_id = _publish(client, _atom("REQ-CHECK", "约束校验", "约束校验"))
    with Session(engine) as session:
        with pytest.raises(DBAPIError) as exc:
            session.execute(
                text("UPDATE atom SET status = 'bogus' WHERE id = :id"), {"id": atom["id"]}
            )
            session.commit()
        session.rollback()
    assert "ck_atom_status" in str(exc.value)


def test_duplicate_dependency_edge_is_rejected_by_database(client):
    atom_a, version_a = _publish(client, _atom("REQ-UNIQ-A", "唯一 A", "唯一 A"))
    atom_b, version_b = _publish(client, _atom("REQ-UNIQ-B", "唯一 B", "唯一 B"))
    payload = {
        "source_version_id": version_a,
        "target_atom_id": atom_b["id"],
        "target_version_id": version_b,
        "type": "required",
    }
    created = client.post(f"/api/v1/atoms/{atom_a['id']}/dependencies", json=payload)
    assert created.status_code == 200, created.text
    with Session(engine) as session:
        with pytest.raises(DBAPIError) as exc:
            session.execute(
                text(
                    "INSERT INTO atom_dependency (id, source_version_id, target_atom_id, "
                    "target_version_id, type, status, strength, auto_include, source, "
                    "created_at) VALUES ('dep_dup', :source, :target_atom, "
                    ":target_version, 'required', 'active', 0.8, false, 'manual', now())"
                ),
                {
                    "source": version_a,
                    "target_atom": atom_b["id"],
                    "target_version": version_b,
                },
            )
            session.commit()
        session.rollback()
    assert "uq_atom_dependency_edge" in str(exc.value)


def test_database_rejects_current_version_from_another_atom(client):
    atom, _version_id = _publish(client, _atom("REQ-CUR-1", "当前版本一", "当前版本一"))
    other, other_version_id = _publish(client, _atom("REQ-CUR-2", "当前版本二", "当前版本二"))
    with Session(engine) as session:
        with pytest.raises(DBAPIError) as exc:
            session.execute(
                text("UPDATE atom SET current_version_id = :version WHERE id = :id"),
                {"version": other_version_id, "id": atom["id"]},
            )
            session.commit()
        session.rollback()
    assert "current_version_id must reference a version of the same atom" in str(exc.value)
    assert other["id"] != atom["id"]
