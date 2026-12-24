def _atom(code: str, name: str, statement: str, **extra) -> dict:
    payload = {
        "code": code,
        "name": name,
        "statement": statement,
        "module_path": extra.pop("module_path", "测试/组合"),
        "scope": {"terminals": ["小程序"], "roles": ["用户"]},
        "rules": ["测试规则"],
        "estimate": extra.pop(
            "estimate",
            {"product": 1, "design": 0, "frontend": 1, "backend": 2, "test": 1},
        ),
        "acceptance": extra.pop(
            "acceptance",
            [{"scenario": f"{name}主流程", "given": "前置", "when": "操作", "then": "成功"}],
        ),
    }
    payload.update(extra)
    return payload


def _publish(client, payload: dict):
    created = client.post("/api/v1/atoms", json=payload)
    assert created.status_code == 200, created.text
    atom = created.json()
    version_id = atom["current_version"]["id"]
    assert client.post(f"/api/v1/atoms/versions/{version_id}/publish").status_code == 200
    return atom, version_id


def _project(client, code: str) -> dict:
    response = client.post("/api/v1/projects", json={"code": code, "name": code})
    assert response.status_code == 200, response.text
    return response.json()


def _template(client, code: str, items: list[dict]) -> dict:
    response = client.post(
        "/api/v1/composition-templates",
        json={"code": code, "name": code, "items": items},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_template_pins_selected_version_not_latest(client):
    atom, version_v1 = _publish(client, _atom("REQ-V1", "版本选择", "第一版"))
    v2 = client.post(
        f"/api/v1/atoms/{atom['id']}/versions",
        json={
            "semver": "2.0.0",
            "statement": "第二版",
            "scope": {"terminals": ["小程序"], "roles": ["用户"]},
            "rules": ["测试规则"],
            "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 9, "test": 1},
            "acceptance": [{"scenario": "第二版", "then": "成功"}],
        },
    )
    assert v2.status_code == 200, v2.text
    version_v2 = v2.json()["id"]
    assert client.post(f"/api/v1/atoms/versions/{version_v2}/publish").status_code == 200

    template = _template(
        client,
        "TPL-VERSION",
        [
            {
                "atom_version_id": version_v1,
                "group_key": "v1",
                "group_type": "required",
                "is_default": True,
            }
        ],
    )
    project = _project(client, "P-VERSION")
    result = client.post(
        f"/api/v1/composition-templates/{template['id']}/instantiate",
        json={"project_id": project["id"]},
    )
    assert result.status_code == 200, result.text
    requirements = client.get(f"/api/v1/projects/{project['id']}/requirements").json()
    assert len(requirements) == 1
    assert requirements[0]["atom_version_id"] == version_v1
    assert requirements[0]["estimate"]["backend"] == 2.0


def test_template_required_optional_and_alternative(client):
    atom_a, version_a = _publish(client, _atom("REQ-A", "必选", "A"))
    atom_b, version_b = _publish(client, _atom("REQ-B", "可选", "B"))
    atom_c, version_c = _publish(client, _atom("REQ-C", "默认替代", "C"))
    atom_d, version_d = _publish(client, _atom("REQ-D", "另一个替代", "D"))
    template = _template(
        client,
        "TPL-MIX",
        [
            {"atom_version_id": version_a, "group_key": "main", "group_type": "required"},
            {"atom_version_id": version_b, "group_key": "extra", "group_type": "optional"},
            {
                "atom_version_id": version_c,
                "group_key": "login_method",
                "group_type": "alternative",
                "is_default": True,
            },
            {
                "atom_version_id": version_d,
                "group_key": "login_method",
                "group_type": "alternative",
                "is_default": False,
            },
        ],
    )
    project = _project(client, "P-MIX")
    result = client.post(
        f"/api/v1/composition-templates/{template['id']}/instantiate",
        json={"project_id": project["id"]},
    )
    assert result.status_code == 200, result.text
    requirements = client.get(f"/api/v1/projects/{project['id']}/requirements").json()
    version_ids = {row["atom_version_id"] for row in requirements}
    assert version_ids == {version_a, version_c}

    project2 = _project(client, "P-MIX-2")
    result2 = client.post(
        f"/api/v1/composition-templates/{template['id']}/instantiate",
        json={
            "project_id": project2["id"],
            "include_optional": True,
            "include_item_ids": [
                item["id"]
                for item in client.get(f"/api/v1/composition-templates/{template['id']}").json()[
                    "items"
                ]
                if item["atom_version_id"] == version_d
            ],
        },
    )
    assert result2.status_code == 200, result2.text
    requirements2 = client.get(f"/api/v1/projects/{project2['id']}/requirements").json()
    version_ids2 = {row["atom_version_id"] for row in requirements2}
    assert version_ids2 == {version_a, version_b, version_d}


def test_required_dependency_blocks_invalid_composition(client):
    atom_a, version_a = _publish(client, _atom("REQ-DEP-A", "退款", "退款依赖支付"))
    atom_b, version_b = _publish(client, _atom("REQ-DEP-B", "支付", "支付能力"))
    dependency = client.post(
        f"/api/v1/atoms/{atom_a['id']}/dependencies",
        json={
            "source_version_id": version_a,
            "target_atom_id": atom_b["id"],
            "target_version_id": version_b,
            "type": "required",
        },
    )
    assert dependency.status_code == 200, dependency.text

    template_a = _template(
        client,
        "TPL-DEP-A",
        [{"atom_version_id": version_a, "group_key": "main", "group_type": "required"}],
    )
    project = _project(client, "P-DEP")
    blocked = client.post(
        f"/api/v1/composition-templates/{template_a['id']}/instantiate",
        json={"project_id": project["id"]},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "COMPOSITION_DEPENDENCY"

    template_ab = _template(
        client,
        "TPL-DEP-AB",
        [
            {"atom_version_id": version_a, "group_key": "main", "group_type": "required"},
            {"atom_version_id": version_b, "group_key": "main", "group_type": "required"},
        ],
    )
    project2 = _project(client, "P-DEP-2")
    ok = client.post(
        f"/api/v1/composition-templates/{template_ab['id']}/instantiate",
        json={"project_id": project2["id"]},
    )
    assert ok.status_code == 200, ok.text


def test_atom_variant_and_project_requirement_crud(client):
    family = client.post(
        "/api/v1/families",
        json={"code": "FAM-TEST", "name": "测试族", "module_path": "测试/族"},
    )
    assert family.status_code == 200, family.text
    atom, version_id = _publish(
        client,
        _atom(
            "REQ-CRUD",
            "CRUD 原子",
            "CRUD 测试",
            family_id=family.json()["id"],
            variant={
                "key": "mode",
                "name": "模式",
                "options": ["A", "B"],
                "default_value": "A",
                "estimate_delta": {"backend": 1},
            },
        ),
    )
    detail = client.get(f"/api/v1/atoms/{atom['id']}").json()
    assert detail["family_name"] == "测试族"
    option = detail["variant_options"][0]
    updated = client.patch(
        f"/api/v1/atoms/variant-options/{option['id']}",
        json={"name": "模式（已改）", "estimate_delta": {"backend": 2}},
    )
    # Published version is immutable; variant edits require a draft version.
    assert updated.status_code == 409

    project = _project(client, "P-CRUD")
    requirement = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "R-CRUD",
            "atom_version_id": version_id,
            "variant_config": {"mode": "B"},
        },
    )
    assert requirement.status_code == 200, requirement.text
    assert requirement.json()["estimate"]["backend"] == 3.0

    patched = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement.json()['id']}",
        json={"variant_config": {"mode": "A"}},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["estimate"]["backend"] == 2.0

    removed = client.delete(
        f"/api/v1/projects/{project['id']}/requirements/{requirement.json()['id']}"
    )
    assert removed.status_code == 200
    assert removed.json()["status"] == "excluded"

    archived = client.delete(f"/api/v1/atoms/{atom['id']}")
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"
    assert client.get("/api/v1/atoms/search", params={"q": "CRUD"}).json()["total"] == 0
    assert client.get(f"/api/v1/atoms/{atom['id']}").json()["status"] == "archived"


def test_version_delete_only_for_drafts(client):
    atom, version_v1 = _publish(client, _atom("REQ-VDEL", "版本删除", "v1"))
    v2 = client.post(
        f"/api/v1/atoms/{atom['id']}/versions",
        json={
            "semver": "1.1.0",
            "statement": "v1.1 draft",
            "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 3, "test": 1},
            "acceptance": [{"scenario": "draft", "then": "ok"}],
        },
    )
    assert v2.status_code == 200, v2.text
    deleted = client.delete(f"/api/v1/atoms/versions/{v2.json()['id']}")
    assert deleted.status_code == 200, deleted.text
    protected = client.delete(f"/api/v1/atoms/versions/{version_v1}")
    assert protected.status_code == 409
    assert protected.json()["error"]["code"] == "VERSION_IMMUTABLE"
