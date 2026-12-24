def _published_atom(client, payload):
    created = client.post("/api/v1/atoms", json=payload).json()
    version_id = created["current_version"]["id"]
    client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    return created, version_id


def test_baseline_snapshot_is_frozen(client, atom_payload):
    atom, version_id = _published_atom(client, atom_payload)
    project = client.post("/api/v1/projects", json={"code": "P-BASE", "name": "基线项目"}).json()
    client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={"code": "R-BASE", "atom_version_id": version_id},
    )

    baseline = client.post(
        f"/api/v1/projects/{project['id']}/baselines",
        json={"kind": "Q", "version": "1.0"},
    )
    assert baseline.status_code == 200, baseline.text
    baseline_id = baseline.json()["id"]

    snapshot = client.get(f"/api/v1/baselines/{baseline_id}").json()["snapshot"]
    assert snapshot["requirements"][0]["atom_version"]["id"] == version_id
    assert snapshot["requirements"][0]["atom_version"]["semver"] == "0.1.0"

    # Publishing a new atom version must not change the frozen snapshot.
    client.post(
        f"/api/v1/atoms/{atom['id']}/versions",
        json={
            "semver": "2.0.0",
            "statement": "范围发生不兼容变化",
            "estimate": {"backend": 99},
            "acceptance": [{"scenario": "新验收", "then": "通过"}],
        },
    )
    verified = client.post(f"/api/v1/baselines/{baseline_id}/verify").json()
    assert verified["match"] is True
    assert verified["expected_hash"] == verified["actual_hash"]


def test_baseline_item_projection_and_atom_usage(client, atom_payload):
    atom, version_v1 = _published_atom(client, atom_payload)
    v2 = client.post(
        f"/api/v1/atoms/{atom['id']}/versions",
        json={
            "semver": "1.1.0",
            "statement": "第二版退款描述",
            "scope": atom_payload["scope"],
            "rules": atom_payload["rules"],
            "exclusions": atom_payload["exclusions"],
            "estimate": atom_payload["estimate"],
            "acceptance": atom_payload["acceptance"],
        },
    )
    assert v2.status_code == 200, v2.text
    version_v2 = v2.json()["id"]
    assert client.post(f"/api/v1/atoms/versions/{version_v2}/publish").status_code == 200

    project = client.post("/api/v1/projects", json={"code": "P-USAGE", "name": "使用统计"}).json()
    for code, version_id in (("R-V1", version_v1), ("R-V2", version_v2)):
        created = client.post(
            f"/api/v1/projects/{project['id']}/requirements",
            json={"code": code, "atom_version_id": version_id},
        )
        assert created.status_code == 200, created.text

    baseline = client.post(
        f"/api/v1/projects/{project['id']}/baselines",
        json={"kind": "S", "version": "1.0"},
    )
    assert baseline.status_code == 200, baseline.text
    baseline_id = baseline.json()["id"]

    items = client.get(f"/api/v1/baselines/{baseline_id}/items").json()
    assert len(items) == 2
    assert {item["atom_version_id"] for item in items} == {version_v1, version_v2}
    assert {item["code"] for item in items} == {"R-V1", "R-V2"}
    assert all(item["estimate_total"] == 19 for item in items)

    usage = client.get(f"/api/v1/atoms/{atom['id']}/usage").json()
    assert usage["requirement_count"] == 2
    assert usage["project_count"] == 1
    assert usage["baseline_count"] == 1
    assert len(usage["versions"]) == 2
    assert {row["semver"] for row in usage["versions"]} == {"0.1.0", "1.1.0"}
    assert all(row["requirement_count"] == 1 for row in usage["versions"])
    assert all(row["baseline_count"] == 1 for row in usage["versions"])
    assert {row["project_code"] for row in usage["projects"]} == {"P-USAGE"}
    assert usage["baselines"][0]["kind"] == "S"
    assert usage["baselines"][0]["version"] == "1.0"
