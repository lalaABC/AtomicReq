def _create_and_publish(client, payload):
    created = client.post("/api/v1/atoms", json=payload)
    assert created.status_code == 200, created.text
    detail = created.json()
    version_id = detail["current_version"]["id"]
    published = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 200, published.text
    return detail, version_id


def test_published_version_is_immutable(client, atom_payload):
    detail, version_id = _create_and_publish(client, atom_payload)

    patched = client.patch(
        f"/api/v1/atoms/versions/{version_id}", json={"statement": "被篡改的描述"}
    )
    assert patched.status_code == 409
    assert patched.json()["error"]["code"] == "VERSION_IMMUTABLE"

    new_version = client.post(
        f"/api/v1/atoms/{detail['id']}/versions",
        json={
            "semver": "1.1.0",
            "statement": "已支付订单在未发货前，买家可发起全额退款；退款原因必填。",
            "scope": detail["scope"],
            "rules": detail["rules"],
            "exclusions": detail["exclusions"],
            "estimate": detail["current_version"]["estimate"],
            "acceptance": detail["acceptance_criteria"],
        },
    )
    assert new_version.status_code == 200, new_version.text
    assert new_version.json()["status"] == "draft"

    project = client.post("/api/v1/projects", json={"code": "P-001", "name": "测试项目"}).json()
    requirement = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={"code": "R-001", "atom_version_id": version_id},
    )
    assert requirement.status_code == 200, requirement.text
    assert requirement.json()["atom_version_id"] == version_id


def test_publish_requires_acceptance(client):
    payload = {
        "code": "REQ-NO-AC",
        "name": "没有验收标准的需求",
        "statement": "支持导出 Excel。",
        "acceptance": [],
    }
    created = client.post("/api/v1/atoms", json=payload).json()
    version_id = created["current_version"]["id"]
    published = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 409
    assert published.json()["error"]["code"] == "VERSION_INCOMPLETE"


def test_bd_cannot_publish(bd_client, atom_payload):
    created = bd_client.post("/api/v1/atoms", json=atom_payload).json()
    version_id = created["current_version"]["id"]
    published = bd_client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 403
    assert published.json()["error"]["code"] == "PUBLISH_FORBIDDEN"


def test_publish_gate_blocks_incomplete_atom(client):
    payload = {
        "code": "REQ-INCOMPLETE",
        "name": "缺字段原子",
        "statement": "只写了一句描述",
        "estimate": {"backend": 1},
        "acceptance": [{"scenario": "主流程", "then": "成功"}],
    }
    created = client.post("/api/v1/atoms", json=payload)
    assert created.status_code == 200, created.text
    version_id = created.json()["current_version"]["id"]
    published = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 409
    message = published.json()["error"]["message"]
    assert "适用终端" in message
    assert "适用角色" in message
    assert "五维工时齐备" in message
    assert "业务规则" in message
