def _publish(client, payload):
    created = client.post("/api/v1/atoms", json=payload)
    assert created.status_code == 200, created.text
    detail = created.json()
    version_id = detail["current_version"]["id"]
    assert client.post(f"/api/v1/atoms/versions/{version_id}/publish").status_code == 200
    return detail, version_id


def test_config_variant_adds_delta_to_project_estimate(client, atom_payload):
    detail, version_id = _publish(client, atom_payload)

    option = client.post(
        f"/api/v1/atoms/{detail['id']}/variants",
        json={
            "key": "refund_mode",
            "name": "退款方式",
            "type": "single_select",
            "options": ["原路退回", "退到余额"],
            "default_value": "原路退回",
            "estimate_delta": {"backend": 3},
        },
    )
    # Published versions are immutable; the option must be added to a draft.
    assert option.status_code == 409

    draft = client.post(
        f"/api/v1/atoms/{detail['id']}/versions",
        json={
            "semver": "1.1.0",
            "statement": detail["current_version"]["statement"],
            "scope": detail["scope"],
            "rules": detail["rules"],
            "exclusions": detail["exclusions"],
            "estimate": detail["current_version"]["estimate"],
            "acceptance": detail["acceptance_criteria"],
        },
    ).json()
    option = client.post(
        f"/api/v1/atoms/{detail['id']}/variants",
        json={
            "key": "refund_mode",
            "name": "退款方式",
            "type": "single_select",
            "options": ["原路退回", "退到余额"],
            "default_value": "原路退回",
            "estimate_delta": {"backend": 3},
        },
    )
    assert option.status_code == 200, option.text

    project = client.post("/api/v1/projects", json={"code": "P-VAR", "name": "变体项目"}).json()
    requirement = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "R-VAR",
            "atom_version_id": draft["id"],
            "variant_config": {"refund_mode": "退到余额"},
        },
    )
    assert requirement.status_code == 200, requirement.text
    assert requirement.json()["estimate"]["backend"] == 11.0


def test_derived_variant_merges_delta_and_promotes(client, atom_payload):
    detail, version_id = _publish(client, atom_payload)

    derived = client.post(
        f"/api/v1/atoms/{detail['id']}/derive",
        json={
            "code": "VAR-REFUND-BALANCE",
            "name": "退款到余额",
            "base_atom_version_id": version_id,
            "variant_kind": "customer",
            "delta": {
                "modified": {"statement": {"from": "原路退回", "to": "退款退到平台余额"}},
                "added": {"rules": ["余额退款需财务审核"]},
                "estimate_delta": {"backend": 5},
            },
        },
    )
    assert derived.status_code == 200, derived.text
    variant = derived.json()

    promoted = client.post(
        f"/api/v1/atoms/variants/{variant['id']}/promote", json={"level": "minor"}
    )
    assert promoted.status_code == 200, promoted.text
    version = promoted.json()
    assert version["semver"] == "0.2.0"
    assert version["statement"] == "退款退到平台余额"
    assert version["estimate"]["backend"] == 13.0

    again = client.post(f"/api/v1/atoms/variants/{variant['id']}/promote", json={"level": "minor"})
    assert again.status_code == 409


def test_per_option_estimate_delta(client, atom_payload):
    created = client.post("/api/v1/atoms", json=atom_payload).json()
    version_id = created["current_version"]["id"]

    option = client.post(
        f"/api/v1/atoms/{created['id']}/variants",
        json={
            "key": "refund_mode",
            "name": "退款方式",
            "type": "single_select",
            "options": [
                {"value": "原路退回", "label": "原路退回", "estimate_delta": {"backend": 0}},
                {"value": "退到余额", "label": "退到余额", "estimate_delta": {"backend": 5}},
            ],
            "default_value": "原路退回",
            # Deliberately large fallback: per-option delta must win.
            "estimate_delta": {"backend": 99},
        },
    )
    assert option.status_code == 200, option.text
    assert client.post(f"/api/v1/atoms/versions/{version_id}/publish").status_code == 200

    project = client.post("/api/v1/projects", json={"code": "P-OPT", "name": "选项增量"}).json()
    requirement = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "R-OPT",
            "atom_version_id": version_id,
            "variant_config": {"refund_mode": "退到余额"},
        },
    )
    assert requirement.status_code == 200, requirement.text
    assert requirement.json()["estimate"]["backend"] == 13.0
