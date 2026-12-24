def _published_atom(client, payload):
    created = client.post("/api/v1/atoms", json=payload).json()
    version_id = created["current_version"]["id"]
    client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    return created, version_id


def test_generate_cases_from_acceptance_and_track_coverage(client, atom_payload):
    atom, version_id = _published_atom(client, atom_payload)
    project = client.post("/api/v1/projects", json={"code": "P-TC", "name": "用例项目"}).json()
    client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={"code": "R-TC", "atom_version_id": version_id},
    )

    generated = client.post(f"/api/v1/projects/{project['id']}/testcases/generate")
    assert generated.status_code == 200, generated.text
    assert generated.json()["created"] == 2

    coverage = client.get(f"/api/v1/projects/{project['id']}/coverage").json()
    assert coverage["requirements_total"] == 1
    assert coverage["requirements_with_acceptance"] == 1
    assert coverage["requirements_with_approved_case"] == 0
    assert coverage["end_to_end_covered"] is False

    cases = client.get(f"/api/v1/projects/{project['id']}/testcases").json()
    for case in cases:
        reviewed = client.patch(
            f"/api/v1/testcases/{case['id']}/review", json={"review_status": "approved"}
        )
        assert reviewed.status_code == 200

    coverage = client.get(f"/api/v1/projects/{project['id']}/coverage").json()
    assert coverage["requirements_with_approved_case"] == 1
    assert coverage["end_to_end_covered"] is True

    # A second generation run must be idempotent.
    again = client.post(f"/api/v1/projects/{project['id']}/testcases/generate").json()
    assert again["created"] == 0


def test_acceptance_criterion_cannot_be_added_to_published_version(client, atom_payload):
    _, version_id = _published_atom(client, atom_payload)
    response = client.post(
        f"/api/v1/atom-versions/{version_id}/acceptance",
        json={"scenario": "新增验收", "then": "通过"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "VERSION_IMMUTABLE"
