from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from app.core.db import engine
from app.models import (
    AppUser,
    Atom,
    AtomSearch,
    AtomVersion,
    AuditEvent,
    CandidateRequirement,
    Project,
    ProjectRequirement,
    Tenant,
)
from sqlalchemy import event
from sqlmodel import Session, col, select

BASE = "/api/v1/candidates"
DRAFT = {"code": "HISTORY-01", "name": "历史资产", "statement": "历史需求", "estimate": {"test": 4}}


def seed(client, first="reject", *, project_id=None):
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        row = CandidateRequirement(tenant_id=tenant.id, project_id=project_id, raw_text="合成候选")
        session.add(row)
        session.commit()
        path = f"{BASE}/{row.id}"
    first_response = client.post(
        f"{path}/{first}", json=DRAFT if first == "accept" else {"note": "原裁决理由"}
    )
    assert first_response.status_code == 200, first_response.text
    return path


def body(detail, **overrides):
    (action,) = detail["available_actions"]
    assert action["reason_required"] is True
    result = {key: action[key] for key in ("target_status", "asset_effect")}
    if action["asset_effect"] == "create_draft":
        result["draft"] = DRAFT
    return {
        **result,
        "expected_version": detail["version"],
        "reason": " 新证据已核实 ",
        **overrides,
    }


def test_repeat_corrections_link_each_revision_and_reuse_one_draft(client):
    path = seed(client)
    first = client.get(path + "/decision").json()
    assert client.get(BASE + "/decisions").json()["items"][0]["id"] == first["candidate"]["id"]
    assert first["version"] == first["history"][0]["id"]
    detail = first
    ids = []
    for index, effect in enumerate(["create_draft", "archive_draft", "restore_draft"], start=1):
        request = body(detail)
        assert request["asset_effect"] == effect
        reply = client.post(path + "/corrections", json=request)
        assert reply.status_code == 200, reply.text
        updated = reply.json()
        record = updated["history"][-1]
        assert len(updated["history"]) == index + 1
        assert record["previous_decision_id"] == detail["version"]
        assert record["original_decision_id"] == first["version"]
        assert (
            record["reason"] == "新证据已核实" and record["actor_id"] and record["at"].endswith("Z")
        )
        assert (
            record["role"] == "admin"
            and record["from_status"] == detail["candidate"]["review_status"]
        )
        assert (
            record["to_status"] == updated["candidate"]["review_status"] == request["target_status"]
        )
        asset = updated["asset"]
        assert (
            record["asset_effect"] == effect and record["asset_version_id"] == asset["version_id"]
        )
        assert record["actor_name"]
        ids.append((asset["id"], asset["version_id"]))
        archived = effect == "archive_draft"
        assert updated["candidate"]["matched_atom_id"] == (None if archived else asset["id"])
        with Session(engine) as session:
            search = session.get(AtomSearch, asset["id"])
            assert search is not None
            assert search.status == ("archived" if archived else "draft")
            version = session.get(AtomVersion, asset["version_id"])
            assert version is not None
            assert version.estimate == {"test": 4}
        assert client.get(path + "/decision").json() == updated
        duplicate = client.post(path + "/corrections", json=request)
        assert duplicate.status_code == 409
        assert duplicate.json()["error"]["details"]["next_action"] == "refresh_decision"
        detail = updated
    assert len(set(ids)) == 1
    assert client.post(path + "/reject", json={}).status_code == 409
    assert client.get(BASE).json()["total"] == 0


def test_only_one_concurrent_correction_per_version_and_asset_audit(client):
    path = seed(client, "accept")
    detail = client.get(path + "/decision").json()
    request = body(detail)
    start = Barrier(2)

    def correct():
        start.wait(timeout=10)
        return client.post(path + "/corrections", json=request)

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(correct) for _ in range(2)]
        responses = [future.result(timeout=15) for future in futures]
    assert sorted(response.status_code for response in responses) == [200, 409]
    assert (
        next(r for r in responses if r.status_code == 409).json()["error"]["code"]
        == "CANDIDATE_DECISION_STALE"
    )
    assert client.post(path + "/reject", json={"note": "旧客户端重送"}).status_code == 200
    with Session(engine) as session:
        assert (
            len(session.exec(select(AuditEvent).where(AuditEvent.action == "corrected")).all()) == 1
        )
        assert (
            len(session.exec(select(AuditEvent).where(AuditEvent.action == "archived")).all()) == 1
        )
    assert len(client.get(path + "/decision").json()["history"]) == 2


@pytest.mark.parametrize("first", ["accept", "reject"])
def test_correction_audit_insert_failure_rolls_back_asset_projection_and_decision(client, first):
    path = seed(client, first)
    detail = client.get(path + "/decision").json()

    def interrupt(mapper, connection, row):
        if row.action == "corrected":
            raise RuntimeError("synthetic audit failure")

    event.listen(AuditEvent, "before_insert", interrupt)
    try:
        with pytest.raises(RuntimeError, match="synthetic audit failure"):
            client.post(path + "/corrections", json=body(detail))
    finally:
        event.remove(AuditEvent, "before_insert", interrupt)
    assert client.get(path + "/decision").json() == detail
    with Session(engine) as session:
        atoms = session.exec(select(Atom).where(Atom.code == DRAFT["code"])).all()
        assert [atom.status for atom in atoms] == (["draft"] if first == "accept" else [])
        if atoms:
            search = session.get(AtomSearch, atoms[0].id)
            assert search is not None
            assert search.status == "draft"
        assert not session.exec(
            select(AuditEvent).where(col(AuditEvent.action).in_(["archived", "corrected"]))
        ).all()


def test_empty_reason_cannot_change_decision_and_code_can_be_repaired(client):
    path = seed(client)
    detail = client.get(path + "/decision").json()
    invalid = client.post(path + "/corrections", json=body(detail, reason="  \n"))
    assert invalid.status_code == 422 and invalid.json()["detail"][0]["loc"][-1] == "reason"
    assert client.post("/api/v1/atoms", json=DRAFT).status_code == 200
    collision = client.post(path + "/corrections", json=body(detail))
    assert collision.status_code == 409 and collision.json()["error"]["code"] == "ATOM_CODE_EXISTS"
    assert client.get(path + "/decision").json() == detail
    assert (
        client.post(
            path + "/corrections", json=body(detail, draft={**DRAFT, "code": "FREE"})
        ).status_code
        == 200
    )


@pytest.mark.parametrize("obstacle", ["reference", "published", "publication_audit"])
def test_new_downstream_use_or_publication_blocks_stale_plan_without_side_effects(client, obstacle):
    path = seed(client, "accept")
    detail = client.get(path + "/decision").json()
    with Session(engine) as session:
        atom = session.get(Atom, detail["asset"]["id"])
        assert atom is not None
        if obstacle == "reference":
            project = Project(tenant_id=atom.tenant_id, code="P", name="项目")
            session.add(project)
            session.flush()
            session.add(
                ProjectRequirement(
                    tenant_id=atom.tenant_id,
                    project_id=project.id,
                    code="R",
                    name="需求",
                    atom_version_id=atom.current_version_id,
                )
            )
        elif obstacle == "published":
            version = session.get(AtomVersion, atom.current_version_id)
            assert version is not None
            atom.status = version.status = "published"
            session.add_all([atom, version])
        else:
            session.add(
                AuditEvent(
                    tenant_id=atom.tenant_id,
                    actor_id="import",
                    role="pm",
                    object_type="atom_version",
                    object_id="previous-version",
                    action="published",
                    after={"atom_id": atom.id},
                )
            )
        session.commit()
    response = client.post(path + "/corrections", json=body(detail))
    assert (
        response.status_code == 409
        and response.json()["error"]["code"] == "CANDIDATE_CORRECTION_BLOCKED"
    )
    blocked = client.get(path + "/decision").json()
    assert blocked["available_actions"] == [] and blocked["history"] == detail["history"]
    assert ("project_requirement" if obstacle == "reference" else "发布") in "".join(
        blocked["blockers"]
    )
    assert blocked["candidate"]["review_status"] == "accepted"


def test_role_project_and_tenant_scope_apply_to_listing_read_and_correction(client, bd_client):
    with Session(engine) as session:
        user = session.exec(select(AppUser).where(AppUser.email == "bd@test.local")).one()
        project = Project(tenant_id=user.tenant_id, code="PRIVATE", name="甲部", department="甲部")
        session.add(project)
        session.commit()
        project_id = project.id
    path = seed(client, project_id=project_id)
    request = body(client.get(path + "/decision").json())
    assert bd_client.get(BASE + "/decisions").status_code == 403
    assert bd_client.get(path + "/decision").status_code == 403
    assert bd_client.post(path + "/corrections", json=request).status_code == 403
    with Session(engine) as session:
        user = session.exec(select(AppUser).where(AppUser.email == "bd@test.local")).one()
        user.role, user.department = "pm", "乙部"
        session.add(user)
        session.commit()
    assert bd_client.get(BASE + "/decisions").json()["total"] == 0
    assert bd_client.get(path + "/decision").status_code == 404
    assert bd_client.post(path + "/corrections", json=request).status_code == 404
    with Session(engine) as session:
        user = session.exec(select(AppUser).where(AppUser.email == "bd@test.local")).one()
        user.department = "甲部"
        foreign = Tenant(code="foreign", name="其他租户")
        session.add_all([user, foreign])
        session.flush()
        row = CandidateRequirement(tenant_id=foreign.id, raw_text="其他", review_status="rejected")
        session.add(row)
        session.commit()
        other = f"{BASE}/{row.id}"
    assert bd_client.get(BASE + "/decisions").json()["total"] == 1
    assert bd_client.post(path + "/corrections", json=request).json()["history"][-1]["role"] == "pm"
    assert client.get(other + "/decision").status_code == 404
    assert client.post(other + "/corrections", json=request).status_code == 404


def test_legacy_decision_without_verifiable_root_exposes_note_and_no_write(client):
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        row = CandidateRequirement(
            tenant_id=tenant.id, raw_text="历史", review_status="rejected", review_note="原始备注"
        )
        session.add(row)
        session.commit()
        path = f"{BASE}/{row.id}"
    detail = client.get(path + "/decision").json()
    assert (
        detail["version"] is None and detail["history"] == [] and detail["available_actions"] == []
    )
    assert detail["recorded_note"] == "原始备注" and detail["blockers"]
    response = client.post(
        path + "/corrections",
        json={
            "expected_version": "old",
            "reason": "核对",
            "target_status": "accepted",
            "asset_effect": "create_draft",
            "draft": DRAFT,
        },
    )
    assert response.status_code == 409


@pytest.mark.parametrize("after_archive", [False, True])
def test_conflicting_legacy_decisions_are_visible_and_preserve_the_existing_asset(
    client, after_archive
):
    path = seed(client, "accept")
    original = client.get(path + "/decision").json()
    if after_archive:
        original = client.post(path + "/corrections", json=body(original)).json()
    with Session(engine) as session:
        row = session.get(CandidateRequirement, original["candidate"]["id"])
        assert row is not None
        row.review_status = "rejected"
        session.add(row)
        session.add(
            AuditEvent(
                tenant_id=row.tenant_id,
                actor_id="import",
                role="pm",
                object_type="candidate_requirement",
                object_id=row.id,
                action="rejected",
                reason="旧写端裁决",
            )
        )
        session.commit()
    detail = client.get(path + "/decision").json()
    assert [record["action"] for record in detail["history"]] == [
        *[record["action"] for record in original["history"]],
        "rejected",
    ]
    assert detail["version"] is None and detail["available_actions"] == []
    assert detail["asset"] == original["asset"]
    assert client.post(path + "/corrections", json=body(original)).status_code == 409
    assert client.get(path + "/decision").json() == detail


def test_openapi_names_the_confirmed_effect_required_fields_and_read_recovery(client):
    spec = client.get("/openapi.json").json()
    route = spec["paths"][BASE + "/{candidate_id}/corrections"]["post"]
    schema = route["requestBody"]["content"]["application/json"]["schema"]
    discriminator = schema["discriminator"]
    assert discriminator["propertyName"] == "asset_effect"
    models = spec["components"]["schemas"]
    for effect, ref in discriminator["mapping"].items():
        model = models[ref.rsplit("/", 1)[1]]
        required = {"reason", "expected_version", "asset_effect", "target_status"}
        if effect == "create_draft":
            required.add("draft")
        assert set(model["required"]) == required
        assert model["properties"]["reason"]["minLength"] == 1
    assert models["ReadDecision"]["properties"]["next_action"]["const"] == "refresh_decision"
    assert set(route["responses"]) == {"200", "401", "403", "404", "409", "422", "503"}
