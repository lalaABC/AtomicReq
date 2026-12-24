from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import AppUser, Tenant
from fastapi.testclient import TestClient
from sqlmodel import Session


def _template_payload(code: str, name: str = "导出数据", **extra) -> dict:
    payload = {
        "code": code,
        "name": name,
        "action_key": "export",
        "category": "data_out",
        "status": "active",
        "module_path": "电商/订单/导出",
        "object_schema": {"type": "entity_ref", "examples": ["订单"]},
        "config_schema": {
            "type": "object",
            "required": ["object"],
            "properties": {"object": {"type": "string"}},
        },
        "default_config": {},
        "acceptance_template": [{"scenario": "导出订单", "then": "文件生成"}],
        "estimate_model": {"base": {"backend": 2}},
        "rule_slots": [],
    }
    payload.update(extra)
    return payload


def _atom_payload(code: str, name: str) -> dict:
    return {
        "code": code,
        "name": name,
        "statement": f"{name}的原子说明",
        "module_path": "电商/订单",
        "scope": {"terminals": ["PC后台"], "roles": ["管理员"]},
        "rules": ["测试规则"],
        "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 2, "test": 1},
        "acceptance": [{"scenario": name, "given": "前置", "when": "操作", "then": "成功"}],
    }


def _seed(client) -> dict:
    response = client.post("/api/v1/capabilities/templates/seed-defaults")
    assert response.status_code == 200, response.text
    return response.json()


def _templates(client) -> dict[str, dict]:
    response = client.get("/api/v1/capabilities/templates")
    assert response.status_code == 200, response.text
    return {row["code"]: row for row in response.json()}


def _project(client, code: str = "P-AGENT") -> dict:
    response = client.post("/api/v1/projects", json={"code": code, "name": code})
    assert response.status_code == 200, response.text
    return response.json()


def test_template_crud_and_tenant_isolation(client):
    created = client.post("/api/v1/capabilities/templates", json=_template_payload("CAP-CUSTOM"))
    assert created.status_code == 200, created.text
    template = created.json()
    assert template["code"] == "CAP-CUSTOM"

    updated = client.patch(
        f"/api/v1/capabilities/templates/{template['id']}",
        json={"name": "导出订单数据", "version": "1.1.0"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "导出订单数据"

    # A second tenant must not see or read the template.
    with Session(engine) as session:
        tenant = Tenant(code="tenant-cap", name="能力模板租户 B")
        session.add(tenant)
        session.flush()
        session.add(
            AppUser(
                tenant_id=tenant.id,
                email="admin@tenant-cap.local",
                display_name="租户 B",
                hashed_password=hash_password("b123456"),
                role="admin",
            )
        )
        session.commit()

    with TestClient(app) as tenant_b_client:
        login = tenant_b_client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": "tenant-cap",
                "email": "admin@tenant-cap.local",
                "password": "b123456",
            },
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert tenant_b_client.get("/api/v1/capabilities/templates", headers=headers).json() == []
        cross = tenant_b_client.get(
            f"/api/v1/capabilities/templates/{template['id']}", headers=headers
        )
        assert cross.status_code == 404


def test_template_schema_validation_rejects_invalid_schema(client):
    invalid = _template_payload("CAP-BAD")
    invalid["config_schema"] = {"type": "array", "properties": {}}
    response = client.post("/api/v1/capabilities/templates", json=invalid)
    assert response.status_code == 422

    missing_acceptance = _template_payload("CAP-NO-AC")
    missing_acceptance["acceptance_template"] = []
    response = client.post("/api/v1/capabilities/templates", json=missing_acceptance)
    assert response.status_code == 422


def test_template_update_also_validates_schema(client):
    created = client.post("/api/v1/capabilities/templates", json=_template_payload("CAP-UPDATE"))
    assert created.status_code == 200, created.text
    template_id = created.json()["id"]

    invalid = client.patch(
        f"/api/v1/capabilities/templates/{template_id}",
        json={"config_schema": {"type": "object", "properties": {}}},
    )
    assert invalid.status_code == 422

    invalid_estimate = client.patch(
        f"/api/v1/capabilities/templates/{template_id}",
        json={"estimate_model": {"base": {"backend": -1}}},
    )
    assert invalid_estimate.status_code == 422

    valid = client.patch(
        f"/api/v1/capabilities/templates/{template_id}",
        json={"version": "1.2.0", "acceptance_template": [{"then": "通过"}]},
    )
    assert valid.status_code == 200, valid.text
    assert valid.json()["version"] == "1.2.0"


def test_template_update_creates_immutable_version(client):
    created = client.post("/api/v1/capabilities/templates", json=_template_payload("CAP-VERSIONED"))
    assert created.status_code == 200, created.text
    template_id = created.json()["id"]
    first_version_id = created.json()["current_version_id"]
    assert first_version_id

    updated = client.patch(
        f"/api/v1/capabilities/templates/{template_id}",
        json={
            "config_schema": {
                "type": "object",
                "required": ["object", "format"],
                "properties": {
                    "object": {"type": "string"},
                    "format": {"type": "string"},
                },
            }
        },
    )
    assert updated.status_code == 200, updated.text
    second_version_id = updated.json()["current_version_id"]
    assert second_version_id and second_version_id != first_version_id
    assert updated.json()["version"] == "1.0.1"

    versions = client.get(f"/api/v1/capabilities/templates/{template_id}/versions")
    assert versions.status_code == 200, versions.text
    assert len(versions.json()) == 2

    old = client.get(f"/api/v1/capabilities/template-versions/{first_version_id}")
    assert old.status_code == 200, old.text
    assert "format" not in old.json()["config_schema"].get("required", [])
    new = client.get(f"/api/v1/capabilities/template-versions/{second_version_id}")
    assert "format" in new.json()["config_schema"]["required"]


def test_binding_review_activates_and_projects_to_search(client):
    _seed(client)
    templates = _templates(client)
    export = templates["CAP-EXPORT-DATA"]
    atom = client.post("/api/v1/atoms", json=_atom_payload("REQ-BIND-REVIEW", "导出订单")).json()
    binding = client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": export["id"],
            "object_type": "订单",
        },
    ).json()
    assert binding["template_version_id"] == export["current_version_id"]

    reviewed = client.post(
        f"/api/v1/capabilities/bindings/{binding['id']}/review",
        json={"decision": "approve", "note": "确认映射"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "active"
    assert reviewed.json()["review_status"] == "approved"
    assert reviewed.json()["reviewed_by"]

    hits = client.get(
        "/api/v1/atoms/search",
        params={
            "include_drafts": True,
            "capability_template_id": export["id"],
            "object_type": "订单",
        },
    )
    assert hits.status_code == 200, hits.text
    assert atom["id"] in [row["atom_id"] for row in hits.json()["items"]]


def test_one_primary_binding_per_atom(client):
    _seed(client)
    templates = _templates(client)
    atom = client.post("/api/v1/atoms", json=_atom_payload("REQ-BIND-PRIMARY", "导出订单")).json()
    first = client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-EXPORT-DATA"]["id"],
            "object_type": "订单",
        },
    )
    assert first.status_code == 200, first.text
    second = client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-VIEW-LIST"]["id"],
            "object_type": "订单",
            "is_primary": True,
        },
    )
    assert second.status_code == 409


def test_atom_capability_binding(client):
    _seed(client)
    templates = _templates(client)
    export = templates["CAP-EXPORT-DATA"]

    atom = client.post("/api/v1/atoms", json=_atom_payload("REQ-BIND-EXPORT", "导出订单")).json()
    response = client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": export["id"],
            "object_type": "订单",
            "confidence": 0.9,
        },
    )
    assert response.status_code == 200, response.text
    binding = response.json()
    assert binding["status"] == "proposed"
    assert binding["review_status"] == "pending"

    listed = client.get("/api/v1/capabilities/bindings", params={"template_id": export["id"]})
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [binding["id"]]

    approved = client.patch(
        f"/api/v1/capabilities/bindings/{binding['id']}",
        json={"status": "active", "review_status": "approved"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "active"


def test_agent_search_by_action_object_module(client):
    _seed(client)
    custom = client.post(
        "/api/v1/capabilities/templates",
        json=_template_payload("CAP-ORDER-EXPORT", "订单导出"),
    )
    assert custom.status_code == 200, custom.text
    other = client.post(
        "/api/v1/capabilities/templates",
        json=_template_payload(
            "CAP-FINANCE-EXPORT",
            "财务报表导出",
            module_path="金融/报表/导出",
        ),
    )
    assert other.status_code == 200, other.text

    response = client.get(
        "/api/v1/agent/capabilities/search",
        params={"action": "export", "object": "订单"},
    )
    assert response.status_code == 200, response.text
    codes = [row["code"] for row in response.json()]
    assert "CAP-EXPORT-DATA" in codes
    assert "CAP-ORDER-EXPORT" in codes

    module_filtered = client.get(
        "/api/v1/agent/capabilities/search",
        params={"action": "export", "object": "订单", "module": "电商/订单"},
    )
    assert module_filtered.status_code == 200, module_filtered.text
    filtered_codes = [row["code"] for row in module_filtered.json()]
    assert "CAP-ORDER-EXPORT" in filtered_codes
    # A generic capability template is intentionally reusable across modules.
    assert "CAP-EXPORT-DATA" in filtered_codes
    assert "CAP-FINANCE-EXPORT" not in filtered_codes


def _export_fixture(client) -> tuple[dict, dict, str]:
    _seed(client)
    templates = _templates(client)
    export = templates["CAP-EXPORT-DATA"]
    atom_response = client.post("/api/v1/atoms", json=_atom_payload("REQ-EXPORT-ORDER", "导出订单"))
    assert atom_response.status_code == 200, atom_response.text
    atom = atom_response.json()
    binding = client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": export["id"],
            "object_type": "订单",
            "confidence": 0.95,
        },
    )
    assert binding.status_code == 200, binding.text
    return atom, export, atom["current_version"]["id"]


def test_export_order_candidate_requires_review_without_permission(client):
    _export_fixture(client)
    project = _project(client)
    response = client.post(
        "/api/v1/agent/runs",
        json={"project_id": project["id"], "text": "导出订单"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["run"]["status"] == "review_required"
    candidate = body["candidates"][0]
    assert candidate["template_code"] == "CAP-EXPORT-DATA"
    assert candidate["atom_name"] == "导出订单"
    assert "permission" in candidate["missing_slots"]
    assert candidate["status"] == "review_required"

    requirements = client.get(f"/api/v1/projects/{project['id']}/requirements").json()
    assert requirements == []


def test_candidate_approval_creates_project_requirement(client):
    atom, _, version_id = _export_fixture(client)
    project = _project(client, "P-APPROVE")
    run = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "导出订单",
            "intent": {
                "action": "export",
                "object": "订单",
                "terminal": "PC后台",
                "role": "管理员",
                "config": {"object": "订单", "format": "xlsx"},
                "permissions": ["order:export"],
                "rules": [],
            },
        },
    )
    assert run.status_code == 200, run.text
    body = run.json()
    assert body["run"]["status"] == "pending_review"
    candidate = body["candidates"][0]
    assert candidate["status"] == "pending_review"
    assert candidate["missing_slots"] == []
    assert candidate["atom_version_id"] == version_id

    before = client.get(f"/api/v1/projects/{project['id']}/requirements").json()
    assert before == []

    approved = client.post(
        f"/api/v1/agent/candidates/{candidate['id']}/review",
        json={"decision": "approve", "code": "R-AGENT-EXPORT", "note": "确认"},
    )
    assert approved.status_code == 200, approved.text
    requirement = approved.json()["requirement"]
    assert requirement["code"] == "R-AGENT-EXPORT"
    assert requirement["atom_version_id"] == version_id

    after = client.get(f"/api/v1/projects/{project['id']}/requirements").json()
    assert [row["code"] for row in after] == ["R-AGENT-EXPORT"]


def test_review_required_candidate_cannot_be_approved_without_force(client):
    _export_fixture(client)
    project = _project(client, "P-FORCE")
    run = client.post(
        "/api/v1/agent/runs",
        json={"project_id": project["id"], "text": "导出订单"},
    ).json()
    candidate = run["candidates"][0]
    response = client.post(
        f"/api/v1/agent/candidates/{candidate['id']}/review",
        json={"decision": "approve", "code": "R-BLOCKED"},
    )
    assert response.status_code == 400
    assert client.get(f"/api/v1/projects/{project['id']}/requirements").json() == []


def test_missing_config_produces_review_required(client):
    _seed(client)
    project = _project(client, "P-MISSING-CONFIG")
    run = client.post(
        "/api/v1/agent/runs",
        json={"project_id": project["id"], "text": "查看订单列表"},
    )
    assert run.status_code == 200, run.text
    candidate = run.json()["candidates"][0]
    assert candidate["template_code"] == "CAP-VIEW-LIST"
    assert "config:columns" in candidate["missing_slots"]
    assert candidate["status"] == "review_required"
