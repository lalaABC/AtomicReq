from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from app.core.db import engine
from app.models import Atom, AuditEvent, CandidateRequirement, Project, Tenant
from app.services import audit_service
from app.services.candidate_service import REVIEW_TRANSITIONS, next_review_status
from psycopg.errors import UniqueViolation
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

BASE = "/api/v1/candidates"
ATOM = {"code": "REQ-REVIEW", "name": "审核草稿"}


def test_only_pending_reviews_offer_new_decisions():
    assert REVIEW_TRANSITIONS["pending"] == {"accept": "accepted", "reject": "rejected"}
    for action, target in REVIEW_TRANSITIONS["pending"].items():
        assert next_review_status("pending", action) == target
        assert REVIEW_TRANSITIONS[target] == {}
    assert next_review_status("rejected", "reject") == "rejected"


def seed_candidate(*, review_status="pending", other_tenant=False):
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        if other_tenant:
            tenant = Tenant(code="other", name="Other")
            session.add(tenant)
            session.flush()
        row = CandidateRequirement(
            tenant_id=tenant.id, raw_text="候审文本", review_status=review_status
        )
        session.add(row)
        session.commit()
        return row.id


@pytest.mark.parametrize("first, state", [("accept", "accepted"), ("reject", "rejected")])
def test_only_one_review_decision(client, first, state):
    candidate_id = seed_candidate()
    before = client.get(BASE).json()["items"][0]
    assert before["available_actions"] == ["accept", "reject"]
    target = f"{BASE}/{candidate_id}"
    body = ATOM if first == "accept" else {"note": "原判"}
    response = client.post(f"{target}/{first}", json=body)
    assert response.status_code == 200
    assert response.json()["review_status"] == state
    assert response.json()["available_actions"] == []
    assert client.get(BASE).json() == {"total": 0, "items": []}

    for action, body in [("accept", ATOM), ("reject", {"note": "改判"})]:
        replay = client.post(f"{target}/{action}", json=body)
        if action == first == "reject":
            assert replay.status_code == 200
        else:
            assert replay.status_code == 409
            error = replay.json()["error"]
            assert error["code"] == f"CANDIDATE_ALREADY_{state.upper()}"
            if first == action == "accept":
                assert error["message"] == "Candidate already accepted"
            assert error["details"] == {
                "review_status": state,
                "available_actions": [],
                "next_action": "refresh_candidates",
            }

    with Session(engine) as session:
        row = session.get(CandidateRequirement, candidate_id)
        assert row is not None
        assert row.review_status == state
        assert bool(row.matched_atom_id) == (first == "accept")
        assert row.review_note == ("原判" if first == "reject" else None)
        events = session.exec(select(AuditEvent).where(AuditEvent.object_id == candidate_id)).all()
        assert [event.action for event in events] == [state]


def test_failed_accept_rolls_back_draft_and_can_retry(client, monkeypatch):
    candidate_id = seed_candidate()
    original = audit_service.record

    def interrupt(session, actor, **fields):
        if fields["object_type"] == "candidate_requirement":
            raise RuntimeError("interrupted candidate audit")
        return original(session, actor, **fields)

    with monkeypatch.context() as patch:
        patch.setattr(audit_service, "record", interrupt)
        with pytest.raises(RuntimeError, match="interrupted candidate audit"):
            client.post(f"{BASE}/{candidate_id}/accept", json=ATOM)

    with Session(engine) as session:
        row = session.get(CandidateRequirement, candidate_id)
        assert row is not None
        assert (row.review_status, row.matched_atom_id) == ("pending", None)
        assert session.exec(select(Atom).where(Atom.code == ATOM["code"])).first() is None
    retry = client.post(f"{BASE}/{candidate_id}/accept", json=ATOM)
    assert retry.status_code == 200
    with Session(engine) as session:
        atom = session.get(Atom, retry.json()["matched_atom_id"])
        assert atom is not None
        assert atom.status == "draft"


@pytest.mark.parametrize("other_action", ["accept", "reject"])
def test_concurrent_decisions_apply_only_the_winner(client, other_action):
    candidate_id = seed_candidate()
    barrier = Barrier(2)

    def decide(request):
        action, body = request
        barrier.wait(timeout=10)
        return client.post(f"{BASE}/{candidate_id}/{action}", json=body)

    codes = ["RACE-ONE", "RACE-TWO"]
    requests = [
        ("accept", {**ATOM, "code": codes[0]}),
        (other_action, {**ATOM, "code": codes[1]} if other_action == "accept" else {}),
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(decide, requests))
    assert sorted(reply.status_code for reply in results) == [200, 409]
    winner = next(reply.json() for reply in results if reply.status_code == 200)
    with Session(engine) as session:
        atoms = session.exec(select(Atom).where(col(Atom.code).in_(codes))).all()
        row = session.get(CandidateRequirement, candidate_id)
        assert row is not None
        assert row.review_status == winner["review_status"]
        assert len(atoms) == (1 if row.review_status == "accepted" else 0)
        assert row.matched_atom_id == (atoms[0].id if atoms else None)


def test_unknown_and_hidden_states_do_not_offer_transitions(client):
    unknown_id = seed_candidate(review_status="legacy")
    item = client.get(BASE, params={"review_status": "legacy"}).json()["items"][0]
    assert (item["review_status"], item["available_actions"]) == ("legacy", [])
    unknown = client.post(f"{BASE}/{unknown_id}/reject", json={})
    assert unknown.status_code == 409
    assert unknown.json()["error"]["code"] == "CANDIDATE_REVIEW_UNAVAILABLE"
    hidden_id = seed_candidate(other_tenant=True)
    hidden = client.post(f"{BASE}/{hidden_id}/accept", json=ATOM)
    assert hidden.status_code == 404
    assert "details" not in hidden.json()["error"]


@pytest.mark.parametrize("invalid", ["bad/code", "  ", " a ", "ß" * 64])
def test_invalid_code_identifies_body_field_and_keeps_candidate_pending(client, invalid):
    candidate_id = seed_candidate()
    reply = client.post(f"{BASE}/{candidate_id}/accept", json={**ATOM, "code": invalid})
    assert reply.status_code == 422
    assert reply.json()["detail"][0]["loc"] == ["body", "code"]
    with Session(engine) as session:
        pending = session.get(CandidateRequirement, candidate_id)
        assert pending is not None
        assert pending.review_status == "pending"
        assert not session.exec(select(Atom)).all()
        assert not session.exec(select(AuditEvent)).all()


def test_concurrent_code_collision_keeps_loser_editable_until_human_confirms(client):
    candidate_ids = [seed_candidate(), seed_candidate()]
    barrier = Barrier(2)

    def both_passed_precheck(session, *_):
        if any(isinstance(row, Atom) and row.code == ATOM["code"] for row in session.new):
            barrier.wait(timeout=10)

    def accept(candidate_id):
        return client.post(f"{BASE}/{candidate_id}/accept", json=ATOM)

    event.listen(Session, "before_flush", both_passed_precheck)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(accept, candidate_ids))
    finally:
        event.remove(Session, "before_flush", both_passed_precheck)
    assert sorted(reply.status_code for reply in replies) == [200, 409]
    loser, collision = next(
        (key, reply)
        for key, reply in zip(candidate_ids, replies, strict=True)
        if reply.status_code == 409
    )
    for reply in [collision, accept(loser)]:
        assert reply.status_code == 409
        assert reply.json()["error"] == {
            "code": "ATOM_CODE_EXISTS",
            "message": f"Atom code already exists: {ATOM['code']}",
            "details": {"field": "code", "next_action": "edit_code"},
        }
    decisions = select(AuditEvent).where(AuditEvent.object_type == "candidate_requirement")
    with Session(engine) as session:
        assert session.exec(select(Atom)).one().status == "draft"
        assert session.exec(decisions).one().action == "accepted"
        row = session.get(CandidateRequirement, loser)
        assert row is not None
        assert (row.review_status, row.matched_atom_id) == ("pending", None)
    amended = client.post(f"{BASE}/{loser}/accept", json={**ATOM, "code": " edit-2 "})
    assert amended.status_code == 200
    assert amended.json()["id"] == loser
    with Session(engine) as session:
        amended_atom = session.get(Atom, amended.json()["matched_atom_id"])
        assert amended_atom is not None
        assert amended_atom.code == "EDIT-2"
        assert len(session.exec(decisions).all()) == 2


def test_other_unique_violations_do_not_suggest_changing_the_code(client):
    first = client.post(f"{BASE}/{seed_candidate()}/accept", json=ATOM).json()
    candidate_id = seed_candidate()

    def duplicate_primary_key(session, *_):
        for row in session.new:
            if isinstance(row, Atom):
                row.id = first["matched_atom_id"]

    event.listen(Session, "before_flush", duplicate_primary_key)
    try:
        with pytest.raises(IntegrityError) as failure:
            client.post(f"{BASE}/{candidate_id}/accept", json={**ATOM, "code": "DIFFERENT"})
        orig = failure.value.orig
        assert isinstance(orig, UniqueViolation)
        assert orig.diag.constraint_name == "atom_pkey"
    finally:
        event.remove(Session, "before_flush", duplicate_primary_key)
    with Session(engine) as session:
        pending = session.get(CandidateRequirement, candidate_id)
        assert pending is not None
        assert pending.review_status == "pending"


def test_tenant_candidate_is_readable_and_editable_by_non_admin(client, bd_client):
    """租户级候选：同租户可读可改草案可微调，但裁决仍只有管理员能做。"""
    candidate_id = seed_candidate()
    target = f"{BASE}/{candidate_id}"

    read = bd_client.get(target)
    assert read.status_code == 200, read.text
    edited = bd_client.patch(target, json={"name": "业务改过的草案"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["draft"]["name"] == "业务改过的草案"

    tweaked = bd_client.post(target + "/ai-tweak", json={"instruction": "复用率 70%"})
    assert tweaked.status_code == 200, tweaked.text
    assert tweaked.json()["roi"]["reuse_factor"] == 0.7

    assert bd_client.post(target + "/reject", json={}).status_code == 404
    assert bd_client.post(target + "/accept", json=ATOM).status_code == 404


def test_candidate_list_matches_detail_visibility_for_non_admin(client, bd_client):
    """列表与详情同口径：租户级同租户可见，别的租户与他人项目都不可见。"""
    tenant_candidate = seed_candidate()
    other_tenant_candidate = seed_candidate(other_tenant=True)
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        project = Project(
            tenant_id=tenant.id,
            code="P-OTHER-LIST",
            name="他人项目",
            stage="scoping",
            owner_id=None,
        )
        session.add(project)
        session.flush()
        project_candidate = CandidateRequirement(
            tenant_id=tenant.id, project_id=project.id, raw_text="他人项目候选"
        )
        session.add(project_candidate)
        session.commit()
        project_candidate_id = project_candidate.id

    items = bd_client.get(BASE).json()["items"]
    ids = {item["id"] for item in items}
    assert tenant_candidate in ids
    assert other_tenant_candidate not in ids
    assert project_candidate_id not in ids

    # 列表可见的那条，详情同样能读、能改草案，但仍然不能裁决。
    target = f"{BASE}/{tenant_candidate}"
    assert bd_client.get(target).status_code == 200
    assert bd_client.patch(target, json={"name": "列表与详情同口径"}).status_code == 200
    assert bd_client.post(target + "/reject", json={}).status_code == 404


def test_cross_project_candidate_is_hidden_from_users_without_project_access(client, bd_client):
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        project = Project(
            tenant_id=tenant.id,
            code="P-HIDDEN-CAND",
            name="不可见项目",
            stage="scoping",
            owner_id=None,
        )
        session.add(project)
        session.flush()
        row = CandidateRequirement(
            tenant_id=tenant.id, project_id=project.id, raw_text="项目级候选"
        )
        session.add(row)
        session.commit()
        candidate_id = row.id

    target = f"{BASE}/{candidate_id}"
    assert bd_client.get(target).status_code == 404
    assert bd_client.patch(target, json={"name": "越权修改"}).status_code == 404
    assert bd_client.post(target + "/ai-tweak", json={"instruction": "改名"}).status_code == 404
    assert bd_client.post(target + "/reject", json={}).status_code == 404


def test_openapi_describes_success_and_distinct_recovery_actions(client):
    spec = client.get("/openapi.json").json()
    paths = spec["paths"]

    def resolve(schema):
        return spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[1]]

    def response(method, path, status):
        reply = paths[BASE + path][method]["responses"][status]
        return reply["content"]["application/json"]["schema"]

    fields = set(client.post(f"{BASE}/{seed_candidate()}/reject", json={}).json())
    listing = resolve(response("get", "", "200"))
    record = listing["properties"]["items"]["items"]
    assert set(resolve(record)["required"]) == fields
    for path in ["/draft", "/{candidate_id}/accept", "/{candidate_id}/reject"]:
        assert response("post", path, "200")["$ref"] == record["$ref"]
        assert "422" in paths[BASE + path]["post"]["responses"]
    assert "502" in paths[BASE + "/draft"]["post"]["responses"]

    def recoveries(branch):
        error = resolve(resolve(branch)["properties"]["error"])["properties"]
        action = resolve(error["details"])["properties"]["next_action"]["const"]
        codes = error["code"]
        return {code: action for code in (codes["enum"] if "enum" in codes else [codes["const"]])}

    terminal = recoveries(response("post", "/{candidate_id}/reject", "409"))
    assert set(terminal.values()) == {"refresh_candidates"}
    branches = response("post", "/{candidate_id}/accept", "409")["anyOf"]
    assert {key: value for branch in branches for key, value in recoveries(branch).items()} == {
        **terminal,
        "ATOM_CODE_EXISTS": "edit_code",
    }
