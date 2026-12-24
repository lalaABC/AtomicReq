def _atom(atom_payload: dict, code: str, name: str) -> dict:
    return {**atom_payload, "code": code, "name": name}


def _create(client, payload: dict) -> dict:
    response = client.post("/api/v1/atoms", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_bulk_publish_tags_family_and_archive(client, atom_payload):
    first = _create(client, _atom(atom_payload, "REQ-BULK-1", "批量一"))
    second = _create(client, _atom(atom_payload, "REQ-BULK-2", "批量二"))

    published = client.post(
        "/api/v1/atoms/bulk/publish",
        json={"atom_ids": [first["id"], second["id"], "atom_missing"]},
    )
    assert published.status_code == 200, published.text
    body = published.json()
    assert body["requested"] == 3
    assert body["succeeded"] == 2
    assert body["failed"] == 1
    assert {row["semver"] for row in body["results"] if row["ok"]} == {"0.1.0"}

    family = client.post(
        "/api/v1/families",
        json={"code": "FAM-BULK", "name": "批量族", "module_path": "测试/批量"},
    )
    assert family.status_code == 200, family.text
    family_id = family.json()["id"]

    tagged = client.post(
        "/api/v1/atoms/bulk/tags",
        json={"atom_ids": [first["id"], second["id"]], "add": ["批量", "回归"], "remove": []},
    )
    assert tagged.status_code == 200, tagged.text
    assert tagged.json()["succeeded"] == 2

    assigned = client.post(
        "/api/v1/atoms/bulk/family",
        json={"atom_ids": [first["id"], second["id"]], "family_id": family_id},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["succeeded"] == 2

    first_detail = client.get(f"/api/v1/atoms/{first['id']}").json()
    assert first_detail["status"] == "published"
    assert first_detail["family_id"] == family_id
    assert {"批量", "回归"} <= set(first_detail["tags"])
    assert first_detail["current_version"]["status"] == "published"

    removed = client.post(
        "/api/v1/atoms/bulk/tags",
        json={"atom_ids": [first["id"]], "add": [], "remove": ["回归"]},
    )
    assert removed.status_code == 200
    assert "回归" not in client.get(f"/api/v1/atoms/{first['id']}").json()["tags"]

    archived = client.post(
        "/api/v1/atoms/bulk/archive",
        json={"atom_ids": [first["id"], second["id"]]},
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["succeeded"] == 2
    assert client.get(f"/api/v1/atoms/{first['id']}").json()["status"] == "archived"


def test_bulk_publish_requires_publish_role(bd_client, atom_payload):
    atom = _create(bd_client, _atom(atom_payload, "REQ-BULK-BD", "商务批量"))
    response = bd_client.post("/api/v1/atoms/bulk/publish", json={"atom_ids": [atom["id"]]})
    assert response.status_code == 403
