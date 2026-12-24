def _atom(code: str, name: str, module: str) -> dict:
    return {
        "code": code,
        "name": name,
        "statement": f"{name}的完整需求描述。",
        "module_path": module,
        "scope": {"terminals": ["小程序"], "roles": ["用户"]},
        "rules": ["规则一"],
        "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 2, "test": 1},
        "acceptance": [{"scenario": f"{name}主流程", "then": "成功", "category": "main"}],
    }


def _create_published(client, code: str, name: str, module: str = "测试/关联"):
    created = client.post("/api/v1/atoms", json=_atom(code, name, module))
    assert created.status_code == 200, created.text
    atom = created.json()
    version_id = atom["current_version"]["id"]
    published = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 200, published.text
    return atom, version_id


def _link(client, source_atom, source_version, target_atom, target_version, **overrides):
    payload = {
        "source_version_id": source_version,
        "target_atom_id": target_atom["id"],
        "target_version_id": target_version,
        "type": "required",
        "strength": 0.95,
        "auto_include": True,
        "rationale": "测试关联",
    }
    payload.update(overrides)
    response = client.post(f"/api/v1/atoms/{source_atom['id']}/dependencies", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_dependency_preview_and_auto_include_transitive(client):
    a, va = _create_published(client, "REQ-REL-A", "登录")
    b, vb = _create_published(client, "REQ-REL-B", "注册")
    c, vc = _create_published(client, "REQ-REL-C", "短信验证码")
    _link(client, a, va, b, vb)
    _link(client, b, vb, c, vc, strength=0.9)

    project = client.post("/api/v1/projects", json={"code": "P-REL", "name": "关联项目"}).json()
    preview = client.get(
        f"/api/v1/projects/{project['id']}/requirements/dependency-preview",
        params={"atom_version_id": va},
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    by_code = {row["target_atom_code"]: row for row in body["suggestions"]}
    assert by_code["REQ-REL-B"]["depth"] == 1
    assert by_code["REQ-REL-B"]["recommended"] is True
    assert by_code["REQ-REL-C"]["depth"] == 2
    assert body["recommended_count"] == 2

    created = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "R-REL-A",
            "atom_version_id": va,
            "include_dependency_atom_ids": [b["id"], c["id"]],
        },
    )
    assert created.status_code == 200, created.text
    added = created.json()["auto_added_dependencies"]
    assert {row["code"] for row in added} == {"REQ-REL-B", "REQ-REL-C"}

    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    assert len(detail["requirements"]) == 3
    auto_rows = [row for row in detail["requirements"] if row["auto_added"]]
    assert {row["code"] for row in auto_rows} == {"REQ-REL-B", "REQ-REL-C"}
    assert all(row["source_requirement_id"] == created.json()["id"] for row in auto_rows)

    preview_again = client.get(
        f"/api/v1/projects/{project['id']}/requirements/dependency-preview",
        params={"atom_version_id": va},
    ).json()
    assert all(row["already_included"] for row in preview_again["suggestions"])


def test_explicit_dependency_selection_only_adds_checked_atoms(client):
    a, va = _create_published(client, "REQ-REL-X", "主需求")
    b, vb = _create_published(client, "REQ-REL-Y", "关联一")
    c, vc = _create_published(client, "REQ-REL-Z", "关联二")
    _link(client, a, va, b, vb, type="shared", strength=0.6, auto_include=False)
    _link(client, a, va, c, vc, type="shared", strength=0.6, auto_include=False)

    project = client.post(
        "/api/v1/projects", json={"code": "P-REL-X", "name": "显式关联项目"}
    ).json()
    created = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "R-REL-X",
            "atom_version_id": va,
            "include_dependency_atom_ids": [b["id"]],
        },
    )
    assert created.status_code == 200, created.text
    added = created.json()["auto_added_dependencies"]
    assert [row["code"] for row in added] == ["REQ-REL-Y"]

    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    assert {row["code"] for row in detail["requirements"]} == {"R-REL-X", "REQ-REL-Y"}


def test_dependency_strength_is_validated(client):
    a, va = _create_published(client, "REQ-REL-S", "强度源")
    b, vb = _create_published(client, "REQ-REL-T", "强度目标")
    response = client.post(
        f"/api/v1/atoms/{a['id']}/dependencies",
        json={
            "source_version_id": va,
            "target_atom_id": b["id"],
            "target_version_id": vb,
            "type": "required",
            "strength": 1.5,
        },
    )
    assert response.status_code == 422


def test_related_atoms_are_optional_by_default(client):
    a, va = _create_published(client, "REQ-REL-OPT-A", "主需求")
    b, vb = _create_published(client, "REQ-REL-OPT-B", "推荐关联")
    _link(client, a, va, b, vb, type="shared", strength=0.95, auto_include=True)

    project = client.post(
        "/api/v1/projects", json={"code": "P-REL-OPT", "name": "可选关联项目"}
    ).json()
    preview = client.get(
        f"/api/v1/projects/{project['id']}/requirements/dependency-preview",
        params={"atom_version_id": va},
    ).json()
    assert preview["recommended_count"] == 1
    assert preview["suggestions"][0]["recommended"] is True

    created = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={"code": "R-REL-OPT", "atom_version_id": va},
    )
    assert created.status_code == 200, created.text
    assert created.json()["auto_added_dependencies"] == []
    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    assert [row["code"] for row in detail["requirements"]] == ["R-REL-OPT"]
