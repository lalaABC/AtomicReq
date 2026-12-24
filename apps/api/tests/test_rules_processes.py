import pytest
from app.core.db import engine
from app.models import BusinessRuleVersion
from sqlmodel import Session


def _rule_payload(code: str = "RULE-TEST-001", **extra) -> dict:
    payload = {
        "code": code,
        "name": "测试规则",
        "rule_type": "validation",
        "statement": "测试规则正文",
        "parameter_schema": {
            "type": "object",
            "properties": {"max": {"type": "integer"}},
        },
        "default_params": {"max": 10},
        "severity": "blocking",
    }
    payload.update(extra)
    return payload


def _template(client, code: str = "CAP-EXPORT-DATA") -> dict:
    client.post("/api/v1/capabilities/templates/seed-defaults")
    rows = client.get("/api/v1/capabilities/templates").json()
    return next(row for row in rows if row["code"] == code)


def _process_payload(template_id: str, code: str = "PROC-TEST-001") -> dict:
    return {
        "code": code,
        "name": "测试流程",
        "description": "测试流程说明",
        "steps": [
            {
                "seq": 1,
                "step_key": "submit",
                "step_type": "requirement",
                "capability_template_id": template_id,
                "role": "申请人",
            },
            {
                "seq": 2,
                "step_key": "approve",
                "step_type": "approval",
                "capability_template_id": template_id,
                "role": "审批人",
            },
        ],
    }


def test_rule_crud_version_and_binding(client):
    template = _template(client)
    global_rule = client.post(
        "/api/v1/rules",
        json=_rule_payload("RULE-TEST-GLOBAL", scope="universal"),
    )
    assert global_rule.status_code == 200, global_rule.text
    created = client.post("/api/v1/rules", json=_rule_payload())
    assert created.status_code == 200, created.text
    rule = created.json()
    first_version_id = rule["current_version_id"]
    assert first_version_id

    updated = client.patch(
        f"/api/v1/rules/{rule['id']}",
        json={"statement": "更新后的规则正文", "severity": "warning"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["version"] == "1.0.1"
    assert updated.json()["current_version_id"] != first_version_id

    binding = client.post(
        f"/api/v1/rules/{rule['id']}/bindings",
        json={
            "target_type": "capability_template",
            "target_id": template["id"],
            "priority": 5,
        },
    )
    assert binding.status_code == 200, binding.text
    assert binding.json()["target_type"] == "capability_template"

    applicable = client.get(
        "/api/v1/rules/applicable",
        params={"target_type": "capability_template", "target_id": template["id"]},
    )
    assert applicable.status_code == 200, applicable.text
    codes = [row["code"] for row in applicable.json()]
    assert rule["code"] in codes
    assert global_rule.json()["code"] in codes


def test_process_crud_version_and_module(client):
    template = _template(client, "CAP-APPROVE")
    created = client.post("/api/v1/processes", json=_process_payload(template["id"]))
    assert created.status_code == 200, created.text
    process = created.json()
    assert len(process["steps"]) == 2
    first_version_id = process["current_version_id"]

    updated = client.patch(
        f"/api/v1/processes/{process['id']}",
        json={
            "description": "更新后的流程",
            "steps": [
                {
                    "seq": 1,
                    "step_key": "submit",
                    "step_type": "requirement",
                    "capability_template_id": template["id"],
                }
            ],
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["version"] == "1.0.1"
    assert updated.json()["current_version_id"] != first_version_id
    assert len(updated.json()["steps"]) == 1

    detail = client.get(f"/api/v1/processes/{process['id']}")
    assert detail.status_code == 200, detail.text
    assert len(detail.json()["steps"]) == 1


def test_project_rule_and_process_configs(client):
    template = _template(client)
    rule = client.post("/api/v1/rules", json=_rule_payload("RULE-TEST-CONFIG")).json()
    process = client.post(
        "/api/v1/processes", json=_process_payload(template["id"], "PROC-TEST-CONFIG")
    ).json()
    project = client.post("/api/v1/projects", json={"code": "P-CONFIG", "name": "配置项目"}).json()

    rule_config = client.put(
        f"/api/v1/projects/{project['id']}/rule-configs",
        json={"rule_id": rule["id"], "params": {"max": 20}},
    )
    assert rule_config.status_code == 200, rule_config.text
    assert rule_config.json()["params"] == {"max": 20}

    process_config = client.put(
        f"/api/v1/projects/{project['id']}/process-configs",
        json={"process_id": process["id"], "params": {"skip_notify": True}},
    )
    assert process_config.status_code == 200, process_config.text
    assert process_config.json()["params"] == {"skip_notify": True}

    rule_rows = client.get(f"/api/v1/projects/{project['id']}/rule-configs")
    assert [row["rule_id"] for row in rule_rows.json()] == [rule["id"]]
    process_rows = client.get(f"/api/v1/projects/{project['id']}/process-configs")
    assert [row["process_id"] for row in process_rows.json()] == [process["id"]]


@pytest.mark.parametrize("state", ["draft", "review", "deprecated"])
def test_unpublished_version_cannot_replace_enabled_project_rule(client, state):
    rule = client.post("/api/v1/rules", json=_rule_payload()).raise_for_status().json()
    project = (
        client.post("/api/v1/projects", json={"code": "P-PIN", "name": "项目规则"})
        .raise_for_status()
        .json()
    )
    path = f"/api/v1/projects/{project['id']}/rule-configs"
    pinned = client.put(path, json={"rule_id": rule["id"]}).raise_for_status().json()
    next_version = (
        client.patch(f"/api/v1/rules/{rule['id']}", json={"statement": "修订条款"})
        .raise_for_status()
        .json()["current_version_id"]
    )
    with Session(engine) as session:
        version = session.get(BusinessRuleVersion, next_version)
        assert version is not None
        version.status = state
        session.commit()
    for selection in ({"rule_version_id": next_version}, {}):
        rejected = client.put(path, json={"rule_id": rule["id"], **selection})
        assert rejected.status_code == 409
        assert rejected.json()["error"]["code"] == "RULE_VERSION_NOT_PUBLISHED"
        (saved,) = client.get(path).raise_for_status().json()
        assert saved["enabled"] and saved["rule_version_id"] == pinned["rule_version_id"]
    disabled = (
        client.put(
            path, json={"rule_id": rule["id"], "rule_version_id": next_version, "enabled": False}
        )
        .raise_for_status()
        .json()
    )
    assert disabled["enabled"] is False
