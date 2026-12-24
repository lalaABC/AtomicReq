def _atom_with_slot(client, code: str = "REQ-SLOT-001", **extra) -> dict:
    response = client.post(
        "/api/v1/atoms",
        json={
            "code": code,
            "name": "槽位契约测试",
            "statement": "带声明槽位的原子",
            "module_path": "测试/槽位",
            "estimate": {"backend": 2},
            "acceptance": [{"scenario": "槽位", "then": "合法"}],
            **extra,
        },
    )
    assert response.status_code == 200, response.text
    atom = response.json()
    option = client.post(
        f"/api/v1/atoms/{atom['id']}/variants",
        json={
            "key": "export_scope",
            "name": "导出范围",
            "type": "single_select",
            "options": ["本部门", "全公司"],
            "default_value": "本部门",
            "estimate_delta": {"backend": 3},
        },
    )
    assert option.status_code == 200, option.text
    return atom


def _project(client, code: str) -> dict:
    response = client.post("/api/v1/projects", json={"code": code, "name": code})
    assert response.status_code == 200, response.text
    return response.json()


def test_reference_can_only_fill_declared_slots(client):
    atom = _atom_with_slot(client)
    version_id = atom["current_version"]["id"]
    project = _project(client, "P-SLOT-CONTRACT")

    undeclared = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "R-UNDECLARED",
            "atom_version_id": version_id,
            "variant_config": {"export_format": "xlsx"},
        },
    )
    assert undeclared.status_code == 400, undeclared.text
    assert undeclared.json()["error"]["code"] == "UNDECLARED_VARIANT_SLOT"

    out_of_domain = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "R-OUT-OF-DOMAIN",
            "atom_version_id": version_id,
            "variant_config": {"export_scope": "全宇宙"},
        },
    )
    assert out_of_domain.status_code == 400, out_of_domain.text
    assert out_of_domain.json()["error"]["code"] == "INVALID_VARIANT_VALUE"

    valid = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "R-VALID",
            "atom_version_id": version_id,
            "variant_config": {"export_scope": "全公司"},
        },
    )
    assert valid.status_code == 200, valid.text
    assert valid.json()["estimate"]["backend"] == 5

    requirement_id = valid.json()["id"]
    bad_update = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement_id}",
        json={"variant_config": {"export_scope": "本部门", "row_limit": 5000}},
    )
    assert bad_update.status_code == 400, bad_update.text

    good_update = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement_id}",
        json={"variant_config": {"export_scope": "本部门"}},
    )
    assert good_update.status_code == 200, good_update.text
    assert good_update.json()["estimate"]["backend"] == 2


def _module(client, code: str, name: str) -> dict:
    response = client.post(
        "/api/v1/modules",
        json={
            "code": code,
            "name": name,
            "module_path": name,
            "kind": "business_module",
            "is_navigable": True,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_home_module_is_governance_not_usage_limit(client):
    # 归属域（治理）：订单中心维护这个原子。
    home = _module(client, "MOD-HOME-ORDER", "订单中心")
    # 使用侧：采购模块引用它。
    usage = _module(client, "MOD-USAGE-PROCURE", "采购管理")

    client.post("/api/v1/capabilities/templates/seed-defaults")
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    atom_response = client.post(
        "/api/v1/atoms",
        json={
            "code": "REQ-HOME-REF",
            "name": "导出订单",
            "statement": "订单中心维护的导出能力",
            "module_id": home["id"],
            "module_path": "订单中心",
            "estimate": {"backend": 2},
            "acceptance": [{"scenario": "导出", "then": "成功"}],
        },
    )
    assert atom_response.status_code == 200, atom_response.text
    atom = atom_response.json()
    binding = client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-EXPORT-DATA"]["id"],
            "object_type": "订单",
            "confidence": 0.95,
        },
    )
    assert binding.status_code == 200, binding.text

    project = _project(client, "P-HOME-REF")
    run = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "intent": {
                "action": "export",
                "object": "订单",
                # 使用侧模块：采购管理引用订单中心的原子。
                "module": "采购管理",
                "terminal": "PC后台",
                "role": "管理员",
                "config": {"object": "订单", "format": "xlsx"},
                "permissions": ["order:export"],
                "rules": [],
            },
        },
    )
    assert run.status_code == 200, run.text
    candidate = run.json()["candidates"][0]
    assert candidate["status"] == "pending_review", candidate["missing_slots"]
    assert candidate["module_id"] == usage["id"]
    assert any("使用侧模块 采购管理" in reason for reason in candidate["reasons"])

    approved = client.post(
        f"/api/v1/agent/candidates/{candidate['id']}/review",
        json={"decision": "approve", "code": "R-HOME-REF"},
    )
    assert approved.status_code == 200, approved.text
    requirement = approved.json()["requirement"]
    assert requirement["module_id"] == usage["id"]

    usage_report = client.get(f"/api/v1/atoms/{atom['id']}/usage")
    assert usage_report.status_code == 200, usage_report.text
    report = usage_report.json()
    assert report["home_module_name"] == "订单中心"
    assert report["projects"][0]["module_name"] == "采购管理"
    assert report["projects"][0]["source"] == "agent"
    assert report["capability_bindings"][0]["template_code"] == "CAP-EXPORT-DATA"
    assert report["change_impact"]["reference_count"] == 1
    assert report["breakdowns"]["modules"] == {"采购管理": 1}


def test_usage_breakdowns_include_role_terminal_and_template(client):
    _module(client, "MOD-BREAKDOWN", "报表中心")
    client.post("/api/v1/capabilities/templates/seed-defaults")
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    atom_response = client.post(
        "/api/v1/atoms",
        json={
            "code": "REQ-BREAKDOWN",
            "name": "导出客户",
            "statement": "导出客户",
            "module_path": "客户",
            "estimate": {"backend": 1},
            "acceptance": [{"scenario": "导出", "then": "成功"}],
        },
    )
    atom = atom_response.json()
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-EXPORT-DATA"]["id"],
            "object_type": "客户",
        },
    )
    project = _project(client, "P-BREAKDOWN")
    run = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "intent": {
                "action": "export",
                "object": "客户",
                "terminal": "PC后台",
                "role": "商务",
                "config": {"object": "客户", "format": "xlsx"},
                "permissions": ["customer:export"],
                "rules": [],
            },
        },
    ).json()
    client.post(
        f"/api/v1/agent/candidates/{run['candidates'][0]['id']}/review",
        json={"decision": "approve", "code": "R-BREAKDOWN"},
    )
    report = client.get(f"/api/v1/atoms/{atom['id']}/usage").json()
    assert report["breakdowns"]["roles"] == {"商务": 1}
    assert report["breakdowns"]["terminals"] == {"PC后台": 1}
    assert report["projects"][0]["capability_template_code"] == "CAP-EXPORT-DATA"
