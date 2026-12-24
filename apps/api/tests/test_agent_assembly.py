import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Literal

import pytest
from app.core.actor import Actor
from app.core.config import settings
from app.core.db import engine
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyReview,
    AgentAssemblyRun,
    AppUser,
    Atom,
    AtomDependency,
    AtomVersion,
    BusinessRuleVersion,
    IndustrySolution,
    ModuleVariant,
    ModuleVariantItem,
    ProjectRequirement,
    SolutionModuleBinding,
    Tenant,
)
from app.services import (
    agent_assembly_service,
    ai_growth_service,
    ai_requirement_chat_run,
    ai_requirement_service,
    ai_requirement_tools,
    asset_seed_service,
    pilot_service,
)
from app.services.agent_assembly_proposal import create_run_and_propose
from app.services.ai_requirement_reply import parse_model_reply
from fastapi import HTTPException
from sqlalchemy import event
from sqlmodel import Session, col, select


def _seed_assets() -> None:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        asset_seed_service.ensure_default_rules(session, tenant.id)
        asset_seed_service.ensure_default_processes(session, tenant.id)


def _seed_template(client) -> dict:
    client.post("/api/v1/capabilities/templates/seed-defaults")
    rows = client.get("/api/v1/capabilities/templates").json()
    return next(row for row in rows if row["code"] == "CAP-CREATE-RECORD")


def _atom(client) -> dict:
    module = client.post(
        "/api/v1/modules",
        json={"code": "MOD-AGENT-TRD", "name": "装配商品"},
    )
    assert module.status_code == 200, module.text
    response = client.post(
        "/api/v1/atoms",
        json={
            "code": "REQ-AGENT-CREATE",
            "name": "新增商品",
            "statement": "管理员新增商品",
            "module_path": "商品与交易/商品管理",
            "module_id": module.json()["id"],
            "estimate": {"backend": 2},
            "acceptance": [{"scenario": "新增商品", "then": "成功"}],
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _project(client) -> dict:
    response = client.post("/api/v1/projects", json={"code": "P-AGENT-RICH", "name": "装配"})
    assert response.status_code == 200, response.text
    return response.json()


def _intent() -> dict:
    return {
        "action": "create",
        "object": "商品",
        "terminal": "PC后台",
        "role": "管理员",
        "config": {"object": "商品", "fields": ["名称", "价格"]},
        "permissions": ["product:create"],
        "rules": ["unique"],
    }


def test_candidate_loads_rules_and_processes(client):
    template = _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    binding = client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": template["id"],
            "object_type": "商品",
            "confidence": 0.95,
        },
    )
    assert binding.status_code == 200, binding.text
    project = _project(client)
    response = client.post(
        "/api/v1/agent/runs",
        json={"project_id": project["id"], "intent": _intent()},
    )
    assert response.status_code == 200, response.text
    candidate = response.json()["candidates"][0]
    assert (
        candidate["template_version_id"] == template["current_version_id"]
        and candidate["status"] == "pending_review"
        and candidate["rule_refs"]
        and any(row["code"] == "RULE-CREATE-UNIQUE-001" for row in candidate["rule_refs"])
        and any(row["code"] == "PROC-ORDER-FULFILL" for row in candidate["process_refs"])
    )

    approved = client.post(
        f"/api/v1/agent/candidates/{candidate['id']}/review",
        json={"decision": "approve", "code": "R-AGENT-RICH"},
    )
    assert approved.status_code == 200, approved.text
    requirement = approved.json()["requirement"]
    assert (
        requirement["source"] == "agent"
        and requirement["capability_template_id"] == template["id"]
        and requirement["capability_template_version_id"] == template["current_version_id"]
        and requirement["module_id"]
    )

    rows = client.get(f"/api/v1/projects/{project['id']}/requirements").json()
    assert (
        rows[0]["assembly_run_id"] == response.json()["run"]["id"]
        and rows[0]["assembly_candidate_id"] == candidate["id"]
        and rows[0]["source"] == "agent"
        and rows[0]["process_refs"]
    )


def test_idempotent_assembly_run(client):
    template = _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": template["id"],
            "object_type": "商品",
        },
    )
    project = _project(client)
    payload = {
        "project_id": project["id"],
        "intent": _intent(),
        "idempotency_key": "brief-create-product-001",
    }
    first = client.post("/api/v1/agent/runs", json=payload)
    second = client.post("/api/v1/agent/runs", json=payload)
    assert (
        first.status_code == 200
        and second.status_code == 200
        and first.json()["run"]["id"] == second.json()["run"]["id"]
        and len(second.json()["candidates"]) == 1
    )
    runs = client.get("/api/v1/agent/runs", params={"project_id": project["id"]})
    assert len(runs.json()) == 1


def test_pilot_baseline_is_read_only(client):
    _seed_template(client)
    _seed_assets()
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    for code, name, template_code in (
        ("REQ-PILOT-EXPORT", "导出订单", "CAP-EXPORT-DATA"),
        ("REQ-PILOT-LIST", "查看订单列表", "CAP-VIEW-LIST"),
    ):
        atom = client.post(
            "/api/v1/atoms",
            json={
                "code": code,
                "name": name,
                "statement": name,
                "module_path": "试点/订单",
                "estimate": {"backend": 1},
                "acceptance": [{"scenario": name, "then": "成功"}],
            },
        )
        assert atom.status_code == 200, atom.text
        binding = client.post(
            "/api/v1/capabilities/bindings",
            json={
                "atom_id": atom.json()["id"],
                "template_id": templates[template_code]["id"],
                "object_type": "订单",
            },
        )
        assert binding.status_code == 200, binding.text
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        report = pilot_service.run_pilot(
            session,
            tenant.id,
            [
                {"text": "导出订单", "expected_template": "CAP-EXPORT-DATA"},
                {"text": "查看订单列表", "expected_template": "CAP-VIEW-LIST"},
            ],
        )
    assert (
        report["total"] == 2
        and report["recognized"] == 2
        and report["template_matched"] == 2
        and report["atom_matched"] == 2
    )


def _rich_candidate(client):
    template = _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": template["id"],
            "object_type": "商品",
            "confidence": 0.95,
        },
    )
    project = _project(client)
    response = client.post(
        "/api/v1/agent/runs",
        json={"project_id": project["id"], "intent": _intent()},
    )
    assert response.status_code == 200, response.text
    return project, response.json()["run"], response.json()["candidates"][0]


def _admin_actor() -> Actor:
    with Session(engine) as session:
        admin = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        return Actor(user_id=admin.id, tenant_id=admin.tenant_id, role="admin")


def test_concurrent_idempotent_run_returns_same_result(client):
    import threading

    from app.schemas.capability import AssemblyIntent, AssemblyRunCreate

    project, _, _ = _rich_candidate(client)
    actor = _admin_actor()
    payload = AssemblyRunCreate(
        project_id=project["id"],
        intent=AssemblyIntent(**_intent()),
        idempotency_key="concurrent-idempotency-key",
    )
    barrier = threading.Barrier(2)
    results: list[dict] = []
    errors: list[Exception] = []

    def worker() -> None:
        with Session(engine) as session:
            barrier.wait()
            try:
                results.append(create_run_and_propose(session, actor, payload))
            except Exception as exc:  # pragma: no cover - assertion reports it
                errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert not errors and len(results) == 2 and results[0]["run"]["id"] == results[1]["run"]["id"]

    with Session(engine) as session:
        runs = session.exec(
            select(AgentAssemblyRun).where(
                AgentAssemblyRun.idempotency_key == "concurrent-idempotency-key"
            )
        ).all()
        assert len(runs) == 1
        candidates = session.exec(
            select(AgentAssemblyCandidate).where(AgentAssemblyCandidate.run_id == runs[0].id)
        ).all()
        assert len(candidates) == 1


def test_concurrent_review_has_one_terminal_decision(client):
    import threading

    from app.schemas.capability import AssemblyReviewRequest

    _, run, candidate = _rich_candidate(client)
    actor = _admin_actor()
    barrier = threading.Barrier(2)
    outcomes: list[tuple[str, str]] = []
    errors: list[Exception] = []

    def worker(decision: Literal["approve", "reject"]) -> None:
        with Session(engine) as session:
            barrier.wait()
            try:
                result = agent_assembly_service.review_candidate(
                    session,
                    actor,
                    candidate["id"],
                    AssemblyReviewRequest(decision=decision),
                )
                outcomes.append(("ok", result["candidate"]["status"]))
            except HTTPException as exc:
                outcomes.append(("http", str(exc.status_code)))
            except Exception as exc:  # pragma: no cover - assertion reports it
                errors.append(exc)

    threads = [
        threading.Thread(target=worker, args=("approve",)),
        threading.Thread(target=worker, args=("reject",)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert not errors
    assert sorted(outcomes, key=lambda item: item[0]) == [
        ("http", "409"),
        ("ok", "approved"),
    ] or sorted(outcomes, key=lambda item: item[0]) == [("http", "409"), ("ok", "rejected")]
    terminal = next(status for kind, status in outcomes if kind == "ok")
    assert terminal in {"approved", "rejected"}

    with Session(engine) as session:
        stored = session.get(AgentAssemblyCandidate, candidate["id"])
        assert stored is not None
        assert stored.status == terminal
        reviews = session.exec(
            select(AgentAssemblyReview).where(AgentAssemblyReview.candidate_id == candidate["id"])
        ).all()
        assert len(reviews) == 1
        requirements = session.exec(
            select(ProjectRequirement).where(
                ProjectRequirement.assembly_candidate_id == candidate["id"]
            )
        ).all()
        assert len(requirements) == (1 if terminal == "approved" else 0)
        stored_run = session.get(AgentAssemblyRun, run["id"])
        assert stored_run is not None
        assert stored_run.status == terminal


def test_approve_failure_rolls_back_requirement_and_review(client, monkeypatch):
    from app.schemas.capability import AssemblyReviewRequest

    _, run, candidate = _rich_candidate(client)
    actor = _admin_actor()

    class Boom:
        def __init__(self, **kwargs):
            raise RuntimeError("synthetic review write failure")

    monkeypatch.setattr(agent_assembly_service, "AgentAssemblyReview", Boom)
    with Session(engine) as session:
        try:
            agent_assembly_service.review_candidate(
                session,
                actor,
                candidate["id"],
                AssemblyReviewRequest(decision="approve"),
            )
        except RuntimeError:
            session.rollback()
        else:  # pragma: no cover
            raise AssertionError("synthetic failure did not fire")

    with Session(engine) as session:
        stored = session.get(AgentAssemblyCandidate, candidate["id"])
        assert stored is not None
        assert stored.status == "pending_review"
        assert (
            session.exec(
                select(AgentAssemblyReview).where(
                    AgentAssemblyReview.candidate_id == candidate["id"]
                )
            ).all()
            == []
        )
        assert (
            session.exec(
                select(ProjectRequirement).where(
                    ProjectRequirement.assembly_candidate_id == candidate["id"]
                )
            ).all()
            == []
        )
        stored_run = session.get(AgentAssemblyRun, run["id"])
        assert stored_run is not None
        assert stored_run.status == "pending_review"


def test_idempotency_key_conflict_rejects_changed_payload(client):
    project, _, _ = _rich_candidate(client)
    key = "conflict-idempotency-key"
    first = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要新增商品",
            "intent": _intent(),
            "idempotency_key": key,
        },
    )
    assert first.status_code == 200, first.text
    changed_text = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要新增订单",
            "intent": _intent(),
            "idempotency_key": key,
        },
    )
    assert (
        changed_text.status_code == 409
        and changed_text.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"
    )

    other_response = client.post(
        "/api/v1/projects", json={"code": "P-AGENT-OTHER", "name": "另一个装配项目"}
    )
    assert other_response.status_code == 200, other_response.text
    other_project = other_response.json()
    changed_project = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": other_project["id"],
            "text": "客户要新增商品",
            "intent": _intent(),
            "idempotency_key": key,
        },
    )
    assert (
        changed_project.status_code == 409
        and changed_project.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"
    )


def test_run_status_waits_for_all_candidate_terminal_states(client):
    from app.schemas.capability import AssemblyReviewRequest

    _, run, first_candidate = _rich_candidate(client)
    with Session(engine) as session:
        stored_run = session.get(AgentAssemblyRun, run["id"])
        assert stored_run is not None
        second = AgentAssemblyCandidate(
            tenant_id=stored_run.tenant_id,
            run_id=run["id"],
            template_id=first_candidate["template_id"],
            object_type="订单",
            status="pending_review",
        )
        session.add(second)
        session.commit()
        second_id = second.id

    actor = _admin_actor()
    with Session(engine) as session:
        agent_assembly_service.review_candidate(
            session,
            actor,
            first_candidate["id"],
            AssemblyReviewRequest(decision="reject"),
        )
    with Session(engine) as session:
        stored_run = session.get(AgentAssemblyRun, run["id"])
        assert stored_run is not None
        assert stored_run.status == "pending_review"

    with Session(engine) as session:
        agent_assembly_service.review_candidate(
            session,
            actor,
            second_id,
            AssemblyReviewRequest(decision="reject"),
        )
    with Session(engine) as session:
        stored_run = session.get(AgentAssemblyRun, run["id"])
        assert stored_run is not None
        assert stored_run.status == "rejected"
        reviews = session.exec(
            select(AgentAssemblyReview).where(
                col(AgentAssemblyReview.candidate_id).in_([first_candidate["id"], second_id])
            )
        ).all()
        assert len(reviews) == 2


def test_run_history_offset_keeps_order_and_no_overlap(client):
    from datetime import UTC, datetime, timedelta

    _seed_template(client)
    _seed_assets()
    project = _project(client)
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        base = datetime(2026, 1, 1, tzinfo=UTC)
        for index in range(51):
            session.add(
                AgentAssemblyRun(
                    tenant_id=tenant.id,
                    project_id=project["id"],
                    actor_id="seed",
                    input_text=f"历史输入 {index}",
                    intent={"action": "create", "object": "商品"},
                    status="review_required",
                    created_at=base + timedelta(seconds=index),
                )
            )
        session.commit()
    first = client.get(
        "/api/v1/agent/runs",
        params={"project_id": project["id"], "limit": 50, "offset": 0},
    )
    second = client.get(
        "/api/v1/agent/runs",
        params={"project_id": project["id"], "limit": 50, "offset": 50},
    )
    assert first.status_code == 200 and second.status_code == 200
    first_rows = first.json()
    second_rows = second.json()
    assert (
        len(first_rows) == 50
        and len(second_rows) == 1
        and first_rows[-1]["input_text"] == "历史输入 1"
        and second_rows[0]["input_text"] == "历史输入 0"
        and {row["id"] for row in first_rows}.isdisjoint({row["id"] for row in second_rows})
    )


def test_candidate_missing_slots_can_be_supplemented_before_approval(client):
    _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-CREATE-RECORD"]["id"],
            "object_type": "商品",
        },
    )
    project = _project(client)
    created = client.post(
        "/api/v1/agent/runs",
        json={"project_id": project["id"], "text": "客户要新增商品"},
    )
    assert created.status_code == 200, created.text
    candidate = created.json()["candidates"][0]
    assert (
        "config:fields" in candidate["missing_slots"] and "permission" in candidate["missing_slots"]
    )

    approved = client.post(
        f"/api/v1/agent/candidates/{candidate['id']}/review",
        json={
            "decision": "approve",
            "slot_values": {
                "config:fields": "名称,价格",
                "permission": "product:create",
            },
        },
    )
    assert (
        approved.status_code == 200
        and approved.json()["candidate"]["missing_slots"] == []
        and approved.json()["requirement"]["source"] == "agent"
    )
    detail = client.get(f"/api/v1/projects/{project['id']}/requirements").json()
    assert len(detail) == 1 and detail[0]["name"]


def test_idempotency_compares_effective_text_intent_both_directions(client):
    project = _project(client)
    key = "intent-direction-key"
    explicit = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要通知客户",
            "intent": _intent(),
            "idempotency_key": key,
        },
    )
    assert explicit.status_code == 200, explicit.text
    text_only = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要通知客户",
            "idempotency_key": key,
        },
    )
    assert (
        text_only.status_code == 409
        and text_only.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"
    )

    reverse_key = "intent-direction-key-2"
    first_text = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要通知客户",
            "idempotency_key": reverse_key,
        },
    )
    assert first_text.status_code == 200, first_text.text
    explicit_after_text = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要通知客户",
            "intent": _intent(),
            "idempotency_key": reverse_key,
        },
    )
    assert (
        explicit_after_text.status_code == 409
        and explicit_after_text.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"
    )


def test_idempotency_same_text_only_payload_replays(client):
    project = _project(client)
    payload = {
        "project_id": project["id"],
        "text": "客户要通知客户",
        "idempotency_key": "text-only-replay-key",
    }
    first = client.post("/api/v1/agent/runs", json=payload)
    second = client.post("/api/v1/agent/runs", json=payload)
    assert (
        first.status_code == 200
        and second.status_code == 200
        and first.json()["run"]["id"] == second.json()["run"]["id"]
    )


def test_idempotency_replay_after_slot_supplement_uses_original_request(client):
    _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-CREATE-RECORD"]["id"],
            "object_type": "商品",
        },
    )
    project = _project(client)
    key = "supplement-replay-key"
    payload = {
        "project_id": project["id"],
        "text": "客户要新增商品",
        "idempotency_key": key,
    }
    first = client.post("/api/v1/agent/runs", json=payload)
    assert first.status_code == 200, first.text
    candidate = first.json()["candidates"][0]
    approved = client.post(
        f"/api/v1/agent/candidates/{candidate['id']}/review",
        json={
            "decision": "approve",
            "slot_values": {"config:fields": "名称,价格", "permission": "product:create"},
        },
    )
    assert approved.status_code == 200, approved.text
    replay = client.post("/api/v1/agent/runs", json=payload)
    assert replay.status_code == 200 and replay.json()["run"]["id"] == first.json()["run"]["id"]


def test_legacy_supplemented_run_replays_text_only_after_upgrade(client):
    _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-CREATE-RECORD"]["id"],
            "object_type": "商品",
        },
    )
    project = _project(client)
    key = "legacy-supplement-key"
    payload = {
        "project_id": project["id"],
        "text": "客户要新增商品",
        "idempotency_key": key,
    }
    created = client.post("/api/v1/agent/runs", json=payload)
    assert created.status_code == 200, created.text
    run = created.json()["run"]
    candidate = created.json()["candidates"][0]
    approved = client.post(
        f"/api/v1/agent/candidates/{candidate['id']}/review",
        json={
            "decision": "approve",
            "slot_values": {"config:fields": "名称,价格", "permission": "product:create"},
        },
    )
    assert approved.status_code == 200, approved.text

    # Simulate a database upgraded by a8 before b9: request_intent was copied
    # from the already-supplemented run.intent and no original evidence exists.
    with Session(engine) as session:
        stored = session.get(AgentAssemblyRun, run["id"])
        assert stored is not None
        stored.request_intent = stored.intent
        stored.request_intent_known = False
        session.add(stored)
        session.commit()

    replay = client.post("/api/v1/agent/runs", json=payload)
    assert replay.status_code == 200 and replay.json()["run"]["id"] == run["id"]
    with Session(engine) as session:
        assert (
            len(
                session.exec(
                    select(AgentAssemblyCandidate).where(AgentAssemblyCandidate.run_id == run["id"])
                ).all()
            )
            == 1
        )
        assert (
            len(
                session.exec(
                    select(ProjectRequirement).where(
                        ProjectRequirement.assembly_run_id == run["id"]
                    )
                ).all()
            )
            == 1
        )


def test_text_intent_extracts_fields_permissions_and_constraints(client):
    _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-CREATE-RECORD"]["id"],
            "object_type": "商品",
        },
    )
    project = _project(client)
    text = (
        "客户要新增商品，字段包括名称、价格；权限：product:create；"
        "满 10 件走批量价，每天 18 点截单。"
    )
    created = client.post("/api/v1/agent/runs", json={"project_id": project["id"], "text": text})
    assert created.status_code == 200, created.text
    run = created.json()["run"]
    candidate = created.json()["candidates"][0]
    assert (
        run["intent"]["action"] == "create"
        and run["intent"]["object"] == "商品"
        and run["intent"]["permissions"] == ["product:create"]
        and candidate["proposed_config"]["fields"] == ["名称", "价格"]
        and candidate["proposed_config"]["constraints"]
        and "config:fields" not in candidate["missing_slots"]
        and "permission" not in candidate["missing_slots"]
    )

    approved = client.post(
        f"/api/v1/agent/candidates/{candidate['id']}/review",
        json={
            "decision": "approve",
            "slot_values": {"rule:validation": "batch-price"},
        },
    )
    assert approved.status_code == 200, approved.text
    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    requirements = detail["requirements"]
    assert len(requirements) == 1
    confirmation = next(
        row
        for row in requirements[0]["project_rules"]
        if isinstance(row, dict) and row.get("kind") == "agent_assembly_confirmation"
    )
    assert (
        confirmation["fields"] == ["名称", "价格"]
        and confirmation["permissions"] == ["product:create"]
        and confirmation["constraints"]
        and confirmation["original_text"] == text
    )


def test_text_intent_uses_action_object_proximity(client):
    project = _project(client)
    samples = [
        ("加盟茶饮店在报货小程序新增订单，字段包括门店、鲜果箱数。", "create", "订单"),
        ("督导导出冷链特批后的订单脱敏数据。", "export", "订单"),
        ("区域督导审批采购单，权限：purchase:approve。", "approve", "采购"),
    ]
    for text, action, obj in samples:
        response = client.post(
            "/api/v1/agent/runs", json={"project_id": project["id"], "text": text}
        )
        assert response.status_code == 200, response.text
        intent = response.json()["run"]["intent"]
        assert (intent["action"], intent["object"]) == (action, obj), (text, intent)


def test_unrelated_bound_atom_is_not_used_as_candidate(client):
    _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    with Session(engine) as session:
        stored = session.get(Atom, atom["id"])
        assert stored is not None
        stored.aliases = ["客户管理"]
        session.add(stored)
        session.commit()
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-VIEW-LIST"]["id"],
            "object_type": "客户",
        },
    )
    project = _project(client)
    response = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "查看客户的多模型切换配置与Token额度列表",
        },
    )
    assert response.status_code == 200, response.text
    candidate = response.json()["candidates"][0]
    assert (
        candidate["template_code"] == "CAP-VIEW-LIST"
        and candidate["atom_code"] is None
        and "atom_instance" in candidate["missing_slots"]
    )


def test_legacy_text_retry_with_changed_action_conflicts(client):
    project = _project(client)
    key = "legacy-action-change-key"
    first = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要通知客户",
            "intent": _intent(),
            "idempotency_key": key,
        },
    )
    assert first.status_code == 200, first.text
    with Session(engine) as session:
        stored = session.get(AgentAssemblyRun, first.json()["run"]["id"])
        assert stored is not None
        stored.request_intent_known = False
        session.add(stored)
        session.commit()

    replay = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要通知客户",
            "idempotency_key": key,
        },
    )
    assert (
        replay.status_code == 409 and replay.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"
    )


def test_field_extraction_stops_before_permission_clause(client):
    _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-CREATE-RECORD"]["id"],
            "object_type": "商品",
        },
    )
    project = _project(client)
    text = (
        "客户要新增商品，字段包括名称、价格，权限：product:create；满10件走批量价，每天18点截单。"
    )
    response = client.post("/api/v1/agent/runs", json={"project_id": project["id"], "text": text})
    assert response.status_code == 200, response.text
    run = response.json()["run"]
    candidate = response.json()["candidates"][0]
    assert (
        run["intent"]["permissions"] == ["product:create"]
        and candidate["proposed_config"]["fields"] == ["名称", "价格"]
        and all("权限" not in item for item in candidate["proposed_config"]["fields"])
        and candidate["proposed_config"]["constraints"]
    )


def test_legacy_explicit_module_is_not_dropped_by_text_retry(client):
    project = _project(client)
    key = "legacy-module-key"
    intent = _intent()
    intent["module"] = "销售管理"
    first = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要新增商品",
            "intent": intent,
            "idempotency_key": key,
        },
    )
    assert first.status_code == 200, first.text
    run_id = first.json()["run"]["id"]
    with Session(engine) as session:
        stored = session.get(AgentAssemblyRun, run_id)
        assert stored is not None
        stored.request_intent_known = False
        session.add(stored)
        session.commit()

    omitted = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要新增商品",
            "idempotency_key": key,
        },
    )
    assert (
        omitted.status_code == 409 and omitted.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"
    )

    same_module = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要新增商品",
            "intent": intent,
            "idempotency_key": key,
        },
    )
    assert same_module.status_code == 200 and same_module.json()["run"]["id"] == run_id

    changed_module = dict(intent)
    changed_module["module"] = "合同管理"
    changed = client.post(
        "/api/v1/agent/runs",
        json={
            "project_id": project["id"],
            "text": "客户要新增商品",
            "intent": changed_module,
            "idempotency_key": key,
        },
    )
    assert changed.status_code == 409, changed.text


def test_field_extraction_keeps_legal_permission_fields_and_no_colon_clause(client):
    _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-CREATE-RECORD"]["id"],
            "object_type": "商品",
        },
    )
    project = _project(client)
    text = (
        "客户要新增商品，字段包括名称、价格、权限等级、权限状态，"
        "权限包括product:create_enum；禁止越权。"
    )
    response = client.post("/api/v1/agent/runs", json={"project_id": project["id"], "text": text})
    assert response.status_code == 200, response.text
    candidate = response.json()["candidates"][0]
    assert candidate["proposed_config"]["fields"] == [
        "名称",
        "价格",
        "权限等级",
        "权限状态",
    ] and response.json()["run"]["intent"]["permissions"] == ["product:create_enum"]


def test_ai_chat_persists_assistant_and_is_idempotent(client, bd_client, monkeypatch):
    _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    # 需求钉住已发布版本，模块路径与规则才在项目范围里可见（草稿版本按 B 不外泄）。
    with Session(engine) as session:
        version = session.get(AtomVersion, atom["current_version"]["id"])
        atom_row = session.get(Atom, atom["id"])
        assert version is not None and atom_row is not None
        version.status = "published"
        atom_row.status = "published"
        session.add(version)
        session.add(atom_row)
        session.commit()
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-CREATE-RECORD"]["id"],
            "object_type": "商品",
        },
    )
    project = _project(client)
    calls = {"count": 0}

    def fake_agent(payload):
        calls["count"] += 1
        assert payload["message"] == "客户要新增商品，字段包括名称、价格。"
        return {
            "ok": True,
            "model": "prototype/test-model",
            "data": {
                "reply": "已理解新增商品，请确认价格是否含税。",
                "questions": ["价格是否含税？"],
                "intents": [
                    {
                        "action": "create",
                        "object": "商品",
                        "config": {"fields": ["名称", "价格"]},
                    }
                ],
            },
        }

    monkeypatch.setattr(ai_requirement_service, "_invoke_agent", fake_agent)
    first = client.post(
        "/api/v1/agent/chat",
        json={
            "project_id": project["id"],
            "message": "客户要新增商品，字段包括名称、价格。",
            "idempotency_key": "ai-chat-key",
        },
    )
    assert first.status_code == 200, first.text
    payload = first.json()
    assert (
        payload["run"]["assistant_text"] == "已理解新增商品，请确认价格是否含税。"
        and payload["run"]["assistant_questions"]
        == [{"question": "价格是否含税？", "why": None, "options": [], "required": True}]
        and payload["run"]["model"] == "prototype/test-model"
        and payload["run"]["status"] in {"pending_review", "review_required"}
        and payload["candidates"][0]["proposed_config"]["fields"] == ["名称", "价格"]
    )
    replay = client.post(
        "/api/v1/agent/chat",
        json={
            "project_id": project["id"],
            "message": "客户要新增商品，字段包括名称、价格。",
            "idempotency_key": "ai-chat-key",
        },
    )
    assert (
        replay.status_code == 200
        and replay.json()["run"]["id"] == payload["run"]["id"]
        and calls["count"] == 1
    )

    adopted = client.post(
        f"/api/v1/agent/candidates/{payload['candidates'][0]['id']}/review",
        json={
            "decision": "approve",
            "code": "R-CONTINUE",
            "slot_values": {"permission": "product:create"},
        },
    )
    assert adopted.status_code == 200, adopted.text
    path = f"/api/v1/projects/{project['id']}"
    excluded = client.post(
        path + "/requirements",
        json={
            "code": "R-LATER",
            "name": "下期仓储",
            "atom_version_id": atom["current_version"]["id"],
        },
    ).json()
    assert client.patch(
        path + "/requirements/" + excluded["id"], json={"status": "excluded"}
    ).is_success
    other = bd_client.post("/api/v1/projects", json={"code": "P-OTHER", "name": "另一客户"}).json()
    assert (
        bd_client.post(
            f"/api/v1/projects/{other['id']}/requirements",
            json={
                "code": "R-OTHER",
                "name": "其他客户私有范围",
                "atom_version_id": atom["current_version"]["id"],
            },
        ).is_success
        and bd_client.post(
            "/api/v1/agent/chat", json={"project_id": project["id"], "message": "续聊"}
        ).status_code
        == 404
        and bd_client.get(path + "/requirements").status_code == 404
        and client.post(
            "/api/v1/agent/chat",
            json={
                "project_id": project["id"],
                "message": payload["run"]["input_text"],
                "idempotency_key": "ai-chat-key",
            },
        ).json()["run"]["id"]
        == payload["run"]["id"]
        and len(client.get(path + "/requirements").json()) == 2
    )
    confirmed = adopted.json()["requirement"]
    assert client.patch(
        path + "/requirements/" + confirmed["id"],
        json={
            "project_rules": [
                {
                    "kind": "agent_assembly_confirmation",
                    "fields": ["名称", "价格", {"label": "未定子字段", "confirmed": False}],
                    "constraints": ["价格含税", {"name": "未定子规则", "confirmed": False}],
                    "original_text": "内部证据",
                },
            ]
        },
    ).is_success

    rule = client.get("/api/v1/rules").json()[0]
    assert (
        client.put(
            path + "/rule-configs",
            json={
                "rule_id": rule["id"],
                "params": {"范围": "公司内", "草案": {"confirmed": False, "value": "未确认参数"}},
                "note": "内部备忘",
            },
        ).is_success
        and bd_client.put(
            f"/api/v1/projects/{other['id']}/rule-configs",
            json={"rule_id": rule["id"], "params": {"范围": "其他客户规则"}},
        ).is_success
    )

    def followup_agent(context):
        # 初始 payload 已瘦身：只带模块计数与对话历史，全量需求/规则明细
        # 改由模型按需调用 inspect_project_scope 获取。内部未确认文本、
        # 已撤回版本与其他项目的数据一律不得出现在初始输入里。
        assert context["scope_counts"]["included"] == 1
        assert context["module_scope"] == [{"module": "商品与交易", "count": 1}]
        assert all(
            text not in str(context)
            for text in (
                "下期仓储",
                "未定子字段",
                "未定子规则",
                "内部证据",
                "内部备忘",
                "其他客户规则",
                "其他客户私有范围",
            )
        )
        assert any(turn["text"] == payload["run"]["input_text"] for turn in context["history"])
        return {
            "ok": True,
            "model": "test",
            "data": {"reply": "已记入本项目", "questions": [], "intents": []},
        }

    monkeypatch.setattr(ai_requirement_service, "_invoke_agent", followup_agent)
    for index, message in enumerate(["价格含税", "下轮讨论仓储"]):
        followup = client.post(
            "/api/v1/agent/chat",
            json={
                "project_id": project["id"],
                "message": message,
                "idempotency_key": f"continue-{index}",
            },
        )
        assert followup.status_code == 200, followup.text
    assert (
        client.post(
            "/api/v1/agent/chat",
            json={
                "project_id": project["id"],
                "message": "价格含税",
                "idempotency_key": "continue-0",
            },
        ).json()["run"]["input_text"]
        == "价格含税"
        and len(client.get(path + "/requirements").json()) == 2
    )
    history = client.get("/api/v1/agent/runs", params={"project_id": project["id"]}).json()
    assert [run["input_text"] for run in history[:2]] == ["下轮讨论仓储", "价格含税"] and len(
        history
    ) == 3


def test_ai_chat_model_failure_is_visible(client, monkeypatch):
    project = _project(client)

    def failing_agent(payload):
        raise HTTPException(
            status_code=502,
            detail={"code": "MODEL_UNAVAILABLE", "message": "模型不可用"},
        )

    monkeypatch.setattr(ai_requirement_service, "_invoke_agent", failing_agent)
    response = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project["id"], "message": "客户要新增商品"},
    )
    assert response.status_code == 502 and response.json()["error"]["code"] == "MODEL_UNAVAILABLE"


def _actor_for_email(email: str) -> Actor:
    with Session(engine) as session:
        user = session.exec(select(AppUser).where(AppUser.email == email)).one()
        return Actor(user_id=user.id, tenant_id=user.tenant_id, role=user.role)


def test_chat_only_sends_published_rule_versions_from_the_selected_project(
    client, bd_client, monkeypatch
):
    project = _project(client)
    other_project = (
        bd_client.post(
            "/api/v1/projects", json={"code": "P-AGENT-RULE-OTHER", "name": "规则隔离项目"}
        )
        .raise_for_status()
        .json()
    )
    references = []
    statements = [
        "甲已发布条款",
        "草稿专属条款",
        "待审专属条款",
        "已停用专属条款",
        "乙已发布条款",
    ]
    for tag, statement, state, target in (
        ("PUBLISHED", "甲已发布条款", "published", project),
        ("DRAFT", "草稿专属条款", "draft", project),
        ("REVIEW", "待审专属条款", "review", project),
        ("DEPRECATED", "已停用专属条款", "deprecated", project),
        ("OTHER", "乙已发布条款", "published", other_project),
    ):
        rule = (
            client.post(
                "/api/v1/rules",
                json={
                    "code": f"RULE-{tag}",
                    "name": tag,
                    "rule_type": "validation",
                    "statement": statement,
                },
            )
            .raise_for_status()
            .json()
        )
        ref = {"rule_id": rule["id"], "rule_version_id": rule["current_version_id"]}
        client.put(f"/api/v1/projects/{target['id']}/rule-configs", json=ref).raise_for_status()
        if target == project:
            references.append({**ref, "statement": "过期缓存" + statement})
            client.patch(
                f"/api/v1/rules/{rule['id']}", json={"statement": "未选择的新版本"}
            ).raise_for_status()
        if state != "published":
            with Session(engine) as session:
                version = session.get(BusinessRuleVersion, ref["rule_version_id"])
                assert version is not None
                version.status = state
                session.commit()
    client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "R-RULE",
            "atom_version_id": _atom(client)["current_version"]["id"],
            "project_rules": references,
        },
    ).raise_for_status()

    calls = []

    def capture(payload):
        calls.append(payload)
        return {"ok": True, "model": "test", "data": {"reply": "已核对", "questions": []}}

    monkeypatch.setattr(ai_requirement_service, "_invoke_agent", capture)
    for account, target in ((client, project), (bd_client, other_project)):
        account.post(
            "/api/v1/agent/chat", json={"project_id": target["id"], "message": "续聊"}
        ).raise_for_status()
    primary, other = calls
    # 初始 payload 已瘦身：规则原文一律不进模型上下文，模型只能按需走
    # inspect_project_scope，因此这里必须一条都不出现。
    for payload in (primary, other):
        serialized = json.dumps(payload, ensure_ascii=False)
        assert all(text not in serialized for text in statements + ["未选择的新版本", "过期缓存"])

    with Session(engine) as session:
        admin_scope = ai_requirement_tools.inspect_project_scope(
            session, _admin_actor(), project["id"]
        )
        other_scope = ai_requirement_tools.inspect_project_scope(
            session, _actor_for_email("bd@test.local"), other_project["id"]
        )
    assert [rule["statement"] for rule in admin_scope["project_rules"]] == ["甲已发布条款"]
    assert [rule["statement"] for rule in other_scope["project_rules"]] == ["乙已发布条款"]
    admin_serialized = json.dumps(admin_scope, ensure_ascii=False)
    assert admin_scope["requirements"][0]["rules"] == ["甲已发布条款"]
    assert all(
        text not in admin_serialized
        for text in ("未选择的新版本", "过期缓存", "草稿专属条款", "待审专属条款", "已停用专属条款")
    )
    assert "甲已发布条款" not in json.dumps(other_scope, ensure_ascii=False)


@pytest.mark.parametrize("state", ["draft", "review", "deprecated"])
def test_followup_does_not_replay_a_previously_published_rule_after_withdrawal(
    client, monkeypatch, state
):
    project = _project(client)
    statement = "仅凭蓝色核对单交货"
    rule = (
        client.post(
            "/api/v1/rules",
            json={
                "code": "RL-DELIVERY",
                "name": "交货",
                "rule_type": "validation",
                "statement": statement,
            },
        )
        .raise_for_status()
        .json()
    )
    selection = {"rule_id": rule["id"], "rule_version_id": rule["current_version_id"]}
    configs = f"/api/v1/projects/{project['id']}/rule-configs"
    client.put(configs, json=selection).raise_for_status()

    with Session(engine) as session:
        before = ai_requirement_tools.inspect_project_scope(session, _admin_actor(), project["id"])
    assert [row["statement"] for row in before["project_rules"]] == [statement]

    with Session(engine) as session:
        version = session.get(BusinessRuleVersion, selection["rule_version_id"])
        assert version is not None
        version.status = state
        session.commit()

    inputs = []

    def respond(payload):
        inputs.append(payload)
        return {"ok": True, "model": "test", "data": {"reply": "已检查", "questions": []}}

    monkeypatch.setattr(ai_requirement_service, "_invoke_agent", respond)
    client.post(
        "/api/v1/agent/chat", json={"project_id": project["id"], "message": "继续核对"}
    ).raise_for_status()
    with Session(engine) as session:
        after = ai_requirement_tools.inspect_project_scope(session, _admin_actor(), project["id"])
    assert after["project_rules"] == []
    assert inputs and statement not in json.dumps(inputs[0], ensure_ascii=False)


def test_followup_keeps_history_of_a_still_published_rule(client, monkeypatch):
    """契约：仍然有效的规则原文必须留在对话历史里，历史过滤只针对已撤回版本。"""
    project = _project(client)
    statement = "仅凭红色核对单收货"
    rule = (
        client.post(
            "/api/v1/rules",
            json={
                "code": "RL-RECEIPT",
                "name": "收货",
                "rule_type": "validation",
                "statement": statement,
            },
        )
        .raise_for_status()
        .json()
    )
    client.put(
        f"/api/v1/projects/{project['id']}/rule-configs",
        json={"rule_id": rule["id"], "rule_version_id": rule["current_version_id"]},
    ).raise_for_status()
    inputs = []

    def respond(payload):
        inputs.append(payload)
        reply = statement if len(inputs) == 1 else "已检查"
        return {"ok": True, "model": "test", "data": {"reply": reply, "questions": []}}

    monkeypatch.setattr(ai_requirement_service, "_invoke_agent", respond)
    chat = "/api/v1/agent/chat"
    client.post(
        chat, json={"project_id": project["id"], "message": "列出当前收货规则"}
    ).raise_for_status()
    client.post(chat, json={"project_id": project["id"], "message": "继续核对"}).raise_for_status()
    with Session(engine) as session:
        scope = ai_requirement_tools.inspect_project_scope(session, _admin_actor(), project["id"])
    assert [row["statement"] for row in scope["project_rules"]] == [statement]
    assert statement in json.dumps(inputs[1]["history"], ensure_ascii=False)


def test_chat_concurrent_key_is_project_scoped_and_model_only_receives_confirmed_scope(
    client, bd_client, monkeypatch
):
    atom = _atom(client)
    admin_project = _project(client)
    bd_project = bd_client.post(
        "/api/v1/projects", json={"code": "P-BD", "name": "商务独立项目"}
    ).json()
    admin_path = f"/api/v1/projects/{admin_project['id']}"
    for code, name in [("R-NOW", "本期专属"), ("R-LATER", "本期不做功能")]:
        added = client.post(
            admin_path + "/requirements",
            json={
                "code": code,
                "name": name,
                "atom_version_id": atom["current_version"]["id"],
                "project_rules": [
                    {
                        "kind": "agent_assembly_confirmation",
                        "fields": ["货号", {"label": "未采纳样本", "confirmed": False}],
                        "constraints": ["货号唯一"],
                    }
                ],
            },
        )
        assert added.is_success, added.text
        if code == "R-LATER":
            assert client.delete(admin_path + "/requirements/" + added.json()["id"]).is_success
    calls = []

    def respond(payload):
        calls.append(payload)
        assert "未采纳样本" not in str(payload)
        assert "本期不做功能" not in str(payload) and "R-LATER" not in str(payload)
        # 初始 payload 已瘦身：确认范围与规则明细只经 inspect_project_scope 下发。
        assert "货号唯一" not in str(payload) and "本期专属" not in str(payload)
        return {"ok": True, "model": "test", "data": {"reply": "已核对", "questions": []}}

    monkeypatch.setattr(ai_requirement_service, "_invoke_agent", respond)
    ready = Barrier(2)

    def send(account, project, key="shared-key"):
        ready.wait(timeout=5)
        return account.post(
            "/api/v1/agent/chat",
            json={
                "project_id": project["id"],
                "idempotency_key": key,
                "message": "继续核对",
            },
        )

    with ThreadPoolExecutor(2) as pool:
        futures = [
            pool.submit(send, client, admin_project),
            pool.submit(send, bd_client, bd_project),
        ]
        responses = [future.result(timeout=10) for future in futures]
    assert (
        sorted(response.status_code for response in responses) == [200, 409]
        and next(response for response in responses if response.status_code == 409).json()["error"][
            "code"
        ]
        == "IDEMPOTENCY_KEY_CONFLICT"
        and len(calls) == 1
    )
    for account, project in [(client, admin_project), (bd_client, bd_project)]:
        assert account.post(
            "/api/v1/agent/chat",
            json={
                "project_id": project["id"],
                "message": "再次核对",
                "idempotency_key": project["id"],
            },
        ).is_success
    assert len(calls) == 3

    with ThreadPoolExecutor(2) as pool:
        competing = [
            pool.submit(send, account, bd_project, "same-project")
            for account in (client, bd_client)
        ]
        responses = [future.result(timeout=10) for future in competing]
        assert sorted(response.status_code for response in responses) == [200, 409]
        assert (
            next(response for response in responses if response.status_code == 409).json()["error"][
                "code"
            ]
            == "IDEMPOTENCY_KEY_CONFLICT"
        )
        repeated = [pool.submit(send, bd_client, bd_project, "same-request") for _ in range(2)]
        responses = [future.result(timeout=10) for future in repeated]
        assert all(response.is_success for response in responses)
        assert responses[0].json()["run"]["id"] == responses[1].json()["run"]["id"]
    assert len(calls) == 5

    with Session(engine) as session:
        admin_scope = ai_requirement_tools.inspect_project_scope(
            session, _admin_actor(), admin_project["id"]
        )
        bd_scope = ai_requirement_tools.inspect_project_scope(
            session, _actor_for_email("bd@test.local"), bd_project["id"]
        )
    admin_serialized = json.dumps(admin_scope, ensure_ascii=False)
    assert [row["name"] for row in admin_scope["requirements"]] == ["本期专属"]
    assert admin_scope["requirements"][0]["rules"] == ["货号唯一"]
    assert "未采纳样本" not in admin_serialized and "本期不做功能" not in admin_serialized
    assert bd_scope["requirements"] == [] and "本期专属" not in json.dumps(
        bd_scope, ensure_ascii=False
    )


def test_chat_does_not_resend_history_about_a_now_excluded_requirement(client, monkeypatch):
    project, atom = _project(client), _atom(client)
    path = f"/api/v1/projects/{project['id']}/requirements"
    row = client.post(
        path,
        json={
            "code": "R-NEXT",
            "name": "期后盘点",
            "atom_version_id": atom["current_version"]["id"],
        },
    ).json()
    calls = []

    def answer(payload):
        calls.append(payload)
        return {"data": {"reply": "已记录"}}

    monkeypatch.setattr(ai_requirement_service, "_invoke_agent", answer)
    for message in ("先讨论期后盘点", "保留登记流程"):
        assert client.post(
            "/api/v1/agent/chat", json={"project_id": project["id"], "message": message}
        ).is_success
    assert (
        client.patch(path + "/" + row["id"], json={"status": "excluded"}).is_success
        and client.post(
            "/api/v1/agent/chat", json={"project_id": project["id"], "message": "继续"}
        ).is_success
        and "保留登记流程" in str(calls[-1]["history"])
        and "期后盘点" not in str(calls[-1])
        and "R-NEXT" not in str(calls[-1])
    )


def test_growth_draft_requires_human_accept(client, monkeypatch):
    monkeypatch.setattr(
        ai_growth_service,
        "_invoke_agent",
        lambda raw_text, project_id, model, **kwargs: {
            "ok": True,
            "model": "prototype/test-model",
            "data": {
                "code": "GROWTH-TEST-001",
                "name": "报货订单新增",
                "statement": "门店可新增报货订单并提交数量。",
                "module_path": "订单域/门店报货",
                "domain": "连锁零售",
                "promotion_type": "standard_feature",
                "sanitized_text": "某客户提出门店新增报货订单。",
                "estimate": {"product": 2, "backend": 4, "test": 1},
                "acceptance": ["有权限的门店可提交报货订单"],
                "confidence": 0.7,
                "reply": "已脱敏，等待人工复核。",
                "questions": [],
            },
        },
    )
    drafted = client.post(
        "/api/v1/candidates/draft",
        json={"raw_text": "杭州王经理提出门店新增报货订单。"},
    )
    assert drafted.status_code == 200, drafted.text
    candidate = drafted.json()
    assert (
        candidate["draft"]["code"] == "GROWTH-TEST-001"
        and candidate["review_status"] == "pending"
        and candidate["raw_text"] == "某客户提出门店新增报货订单。"
    )
    accepted = client.post(
        f"/api/v1/candidates/{candidate['id']}/accept",
        json={
            "code": candidate["draft"]["code"],
            "name": candidate["draft"]["name"],
            "module_path": candidate["draft"]["module_path"],
            "statement": candidate["draft"]["statement"],
            "estimate": candidate["draft"]["estimate"],
            "acceptance": [{"scenario": "有权限门店可提交", "category": "main"}],
        },
    )
    assert accepted.status_code == 200 and accepted.json()["matched_atom_id"]


def test_growth_draft_model_failure_is_visible(client, monkeypatch):
    def failing(*args, **kwargs):
        raise HTTPException(
            status_code=502,
            detail={"code": "MODEL_UNAVAILABLE", "message": "模型不可用"},
        )

    monkeypatch.setattr(ai_growth_service, "_invoke_agent", failing)
    response = client.post("/api/v1/candidates/draft", json={"raw_text": "某客户要新增订单。"})
    assert response.status_code == 502 and response.json()["error"]["code"] == "MODEL_UNAVAILABLE"


def test_question_summary_requires_an_explicit_customer_answer(client, monkeypatch):
    project = _project(client)
    replies = [
        {
            "ok": True,
            "model": "prototype/test-model",
            "data": {
                "reply": "还需要确认价格口径。",
                "questions": [
                    {
                        "question": "商品价格是否含税？",
                        "why": "影响下单结算口径与对账规则",
                        "options": [
                            {
                                "label": "按含税价录入",
                                "value": "商品价格按含税价录入，下单直接取该价结算",
                            },
                            {
                                "label": "按不含税价录入",
                                "value": "商品价格按不含税价录入，下单另加税率",
                            },
                        ],
                    },
                    {
                        "question": "是否需要价格审核？",
                        "why": "决定商品价格由谁确认生效",
                        "options": [
                            {"label": "门店店长审核", "value": "门店店长审核通过后商品价格才生效"},
                            {"label": "总部统一审核", "value": "总部运营统一审核通过后才生效"},
                        ],
                    },
                ],
                "intents": [],
            },
        },
        {
            "ok": True,
            "model": "prototype/test-model",
            "data": {"reply": "已确认。", "questions": [], "intents": []},
        },
    ]
    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda payload: replies.pop(0),
    )
    first = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project["id"], "message": "客户要新增商品", "idempotency_key": "q-1"},
    )
    assert first.status_code == 200, first.text
    summary = client.get("/api/v1/agent/questions/summary")
    assert (
        summary.status_code == 200
        and summary.json()["total_questions"] == 2
        and summary.json()["projects_with_questions"] == 1
    )

    second = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project["id"], "message": "价格含税", "idempotency_key": "q-2"},
    )
    assert (
        second.status_code == 200
        and client.get("/api/v1/agent/questions/summary").json()["total_questions"] == 2
    )
    questions = f"/api/v1/projects/{project['id']}/confirmation-questions"
    item = client.get(questions).json()[0]
    for index in (0, 1):
        answer = f"{questions}/{item['run_id']}/{index}"
        assert client.patch(answer, json={"answer": "含税"}).status_code == 200
    summary = client.get("/api/v1/agent/questions/summary")
    assert summary.json()["total_questions"] == 0 and summary.json()["projects_with_questions"] == 0


# ---------------------------------------------------------------------------
# 检索驱动装配：只读工具的召回、租户隔离与裁剪
# ---------------------------------------------------------------------------


def _seed_atom_for_tenant(
    session: Session, tenant_id: str, code: str, name: str, *, published: bool = True
) -> Atom:
    atom = Atom(
        tenant_id=tenant_id,
        code=code,
        name=name,
        module_path="隔离/验证",
        status="published" if published else "draft",
    )
    session.add(atom)
    session.flush()
    version = AtomVersion(
        tenant_id=tenant_id,
        atom_id=atom.id,
        semver="1.0.0",
        status="published" if published else "draft",
        statement=f"{name}说明",
        content_hash=f"hash-{code}-{tenant_id}",
        estimate={"backend": 2},
    )
    session.add(version)
    session.flush()
    atom.current_version_id = version.id
    session.add(atom)
    session.flush()
    if published:
        from app.services.search_service_reindex import reindex_atom

        reindex_atom(session, atom.id)
    return atom


class _RecordingStdin:
    def __init__(self) -> None:
        self.chunks: list[str] = []
        self.closed = False

    def write(self, text: str) -> int:
        self.chunks.append(text)
        return len(text)

    def flush(self) -> None:
        return None

    def close(self) -> None:
        self.closed = True

    def getvalue(self) -> str:
        return "".join(self.chunks)


class _CausalProc:
    """假进程：发一条检索请求，用 Python 真实回传的 code 组装 done。"""

    def __init__(self, query: str, feature_name: str) -> None:
        self.stdin = _RecordingStdin()
        self.stderr = None
        self.returncode = 0
        self._query = query
        self._feature_name = feature_name
        self.stdout = self._records()

    def _records(self):
        yield json.dumps(
            {
                "type": "tool_request",
                "id": "1",
                "name": "search_standard_assets",
                "args": {"query": self._query, "tier": "atom", "limit": 5},
            },
            ensure_ascii=False,
        )
        response = json.loads(self.stdin.getvalue().splitlines()[-1])
        assert response["type"] == "tool_response" and response["ok"] is True
        code = response["data"]["atoms"][0]["code"]
        yield json.dumps(
            {"type": "delta", "text": f"已命中标准功能 {code}。"},
            ensure_ascii=False,
        )
        yield json.dumps(
            {
                "type": "done",
                "result": {
                    "ok": True,
                    "model": "test",
                    "data": {
                        "reply": "",
                        "questions": [],
                        "system_features": [
                            {
                                "module_l1": "冷库",
                                "name": self._feature_name,
                                "atom_code": code,
                                "origin": "reuse",
                            }
                        ],
                    },
                },
            },
            ensure_ascii=False,
        )

    def poll(self) -> int:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        return 0

    def terminate(self) -> None:
        self.returncode = -15

    def kill(self) -> None:
        self.returncode = -9


def test_search_standard_assets_finds_atoms_beyond_the_old_sixty_cutoff(client, monkeypatch):
    """检索结果经工具通道回传后，模型用真实 code 组装 reuse 候选。"""
    atom_ids = []
    for index in range(61):
        name = "冷库温控巡检" if index == 60 else f"批量标准功能{index:02d}"
        created = client.post(
            "/api/v1/atoms",
            json={
                "code": f"REQ-BULK-{index:03d}",
                "name": name,
                "statement": f"{name}的标准说明",
                "module_path": "批量/资产",
                "scope": {"terminals": ["小程序"], "roles": ["买家"]},
                "estimate": {
                    "product": 1,
                    "design": 1,
                    "frontend": 1,
                    "backend": 1,
                    "test": 1,
                },
                "rules": ["仅本模块可见"],
                "acceptance": [{"scenario": name, "then": "成功"}],
            },
        )
        assert created.status_code == 200, created.text
        atom_ids.append(created.json()["id"])
    published = client.post("/api/v1/atoms/bulk/publish", json={"atom_ids": atom_ids})
    assert published.status_code == 200, published.text
    assert published.json()["succeeded"] == 61, published.json()["results"][:2]

    project = _project(client)
    proc = _CausalProc("冷库温控巡检", "冷库温控巡检")
    monkeypatch.setattr(ai_requirement_chat_run, "spawn_agent", lambda: proc)
    payload = {"project": {"id": project["id"]}, "message": "冷库要温控巡检"}

    events = list(ai_requirement_chat_run.iter_stream_events(payload, actor=_admin_actor()))

    result = next(event["result"] for event in events if event["type"] == "result")
    feature = result["data"]["system_features"][0]
    assert feature["atom_code"] == "REQ-BULK-060"
    assert feature["origin"] == "reuse"
    init_line = json.loads(proc.stdin.getvalue().splitlines()[0])
    serialized_init = json.dumps(init_line, ensure_ascii=False)
    assert "REQ-BULK-060" not in serialized_init
    assert "冷库温控巡检" not in serialized_init


def test_tools_are_tenant_scoped_and_skip_drafts(client):
    """4 个只读工具都严格按 actor.tenant_id 隔离，草稿资产不可见。"""
    from app.services.search_service_reindex import reindex_atom

    with Session(engine) as session:
        tenant_a = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        tenant_b = Tenant(code="tenant-b", name="乙租户")
        session.add(tenant_b)
        session.flush()
        atom_a = _seed_atom_for_tenant(session, tenant_a.id, "REQ-ISO-A", "甲租户收款")
        atom_a2 = _seed_atom_for_tenant(session, tenant_a.id, "REQ-ISO-A2", "甲租户对账")
        atom_b = _seed_atom_for_tenant(session, tenant_b.id, "REQ-ISO-B", "乙租户专属功能")
        draft_atom = _seed_atom_for_tenant(
            session, tenant_a.id, "REQ-ISO-DRAFT", "甲租户草稿功能", published=False
        )
        # 草稿原子也要有检索行，否则 search 的草稿过滤断言是恒真的。
        reindex_atom(session, draft_atom.id)
        solution_b = IndustrySolution(
            tenant_id=tenant_b.id,
            industry_name="乙行业",
            code="SOL-ISO-B",
            name="乙租户方案",
            status="active",
        )
        module_b = ModuleVariant(
            tenant_id=tenant_b.id, code="MOD-ISO-B", name="乙租户模块", status="active"
        )
        session.add(solution_b)
        session.add(module_b)
        session.flush()
        dependency = AtomDependency(
            source_version_id=atom_a.current_version_id or "",
            target_atom_id=atom_b.id,
            type="required",
            rationale="跨租户依赖不应返回",
        )
        same_tenant = AtomDependency(
            source_version_id=atom_a.current_version_id or "",
            target_atom_id=atom_a2.id,
            type="required",
            rationale="收款通常需要配套对账",
        )
        session.add(dependency)
        session.add(same_tenant)
        session.commit()

    actor = _admin_actor()
    with Session(engine) as session:
        search = ai_requirement_tools.search_standard_assets(
            session, actor, query="乙租户专属", tier="all", limit=15
        )
        assert search["atoms"] == [] and search["solutions"] == [] and search["modules"] == []
        for tier, code in (
            ("atom", "REQ-ISO-B"),
            ("atom", "REQ-ISO-DRAFT"),
            ("solution", "SOL-ISO-B"),
            ("module", "MOD-ISO-B"),
        ):
            try:
                ai_requirement_tools.get_asset_detail(session, actor, tier=tier, code=code)
            except ValueError:
                continue
            raise AssertionError(f"{tier}:{code} 不应对本租户可见")
        dependencies = ai_requirement_tools.get_atom_dependencies(
            session, actor, atom_codes=["REQ-ISO-A"]
        )
    assert [row["to"] for row in dependencies["dependencies"]] == ["REQ-ISO-A2"]
    assert dependencies["dependencies"][0]["type"] == "required"


def test_atom_dependencies_exclude_edges_touching_deprecated_atoms(client):
    """D1: 依赖边任一端是已弃用原子，整条边都不返回（与 L3 详情同口径）。"""
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        live = _seed_atom_for_tenant(session, tenant.id, "REQ-LIVE-A", "在用收款")
        live_pair = _seed_atom_for_tenant(session, tenant.id, "REQ-LIVE-B", "在用对账")
        deprecated_target = _seed_atom_for_tenant(session, tenant.id, "REQ-DEP-TGT", "弃用对账")
        deprecated_source = _seed_atom_for_tenant(session, tenant.id, "REQ-DEP-SRC", "弃用付款")
        for atom in (deprecated_target, deprecated_source):
            atom.status = "deprecated"
            session.add(atom)
        session.add_all(
            [
                AtomDependency(  # 目标已弃用
                    source_version_id=live.current_version_id or "",
                    target_atom_id=deprecated_target.id,
                    type="required",
                    rationale="指向已弃用的依赖不应返回",
                ),
                AtomDependency(  # 源已弃用
                    source_version_id=deprecated_source.current_version_id or "",
                    target_atom_id=live_pair.id,
                    type="required",
                    rationale="从已弃用出发的依赖不应返回",
                ),
                AtomDependency(  # 两端都在用：必须照常返回，证明排除不是恒真
                    source_version_id=live.current_version_id or "",
                    target_atom_id=live_pair.id,
                    type="recommended",
                    rationale="收款后建议对账",
                ),
            ]
        )
        session.commit()

    with Session(engine) as session:
        dependencies = ai_requirement_tools.get_atom_dependencies(
            session, _admin_actor(), atom_codes=["REQ-LIVE-A", "REQ-DEP-SRC"]
        )
        with pytest.raises(ValueError, match="未找到已发布的标准功能"):
            ai_requirement_tools.get_asset_detail(
                session, _admin_actor(), tier="atom", code="REQ-DEP-TGT"
            )
    assert [(row["from"], row["to"]) for row in dependencies["dependencies"]] == [
        ("REQ-LIVE-A", "REQ-LIVE-B")
    ]


def _seed_variant(
    session: Session,
    tenant_id: str,
    code: str,
    name: str,
    status: str,
    atoms: list[Atom],
) -> ModuleVariant:
    variant = ModuleVariant(tenant_id=tenant_id, code=code, name=name, status=status)
    session.add(variant)
    session.flush()
    for atom in atoms:
        session.add(
            ModuleVariantItem(
                tenant_id=tenant_id,
                module_variant_id=variant.id,
                atom_id=atom.id,
                atom_version_id=atom.current_version_id or "",
                feature_group="默认分组",
            )
        )
    session.flush()
    return variant


def test_asset_details_hide_draft_solutions_modules_features_and_dependencies(client):
    """同租户的草稿方案、草稿模块、草稿功能与指向草稿的依赖边都不可见。"""
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        published = _seed_atom_for_tenant(session, tenant.id, "REQ-PUB", "已发布收款")
        draft_atom = _seed_atom_for_tenant(
            session, tenant.id, "REQ-DRAFT", "草稿对账", published=False
        )
        active_module = _seed_variant(
            session, tenant.id, "MOD-ACTIVE", "启用模块", "active", [published, draft_atom]
        )
        draft_module = _seed_variant(
            session, tenant.id, "MOD-DRAFT", "草稿模块", "draft", [published]
        )
        active_solution = IndustrySolution(
            tenant_id=tenant.id,
            industry_name="默认行业",
            code="SOL-ACTIVE",
            name="启用方案",
            status="active",
        )
        draft_solution = IndustrySolution(
            tenant_id=tenant.id,
            industry_name="默认行业",
            code="SOL-DRAFT",
            name="草稿方案",
            status="draft",
        )
        session.add(active_solution)
        session.add(draft_solution)
        session.flush()
        session.add(
            SolutionModuleBinding(
                tenant_id=tenant.id,
                solution_id=active_solution.id,
                module_variant_id=active_module.id,
                sort_order=0,
            )
        )
        session.add(
            SolutionModuleBinding(
                tenant_id=tenant.id,
                solution_id=active_solution.id,
                module_variant_id=draft_module.id,
                sort_order=1,
            )
        )
        session.add(
            AtomDependency(
                source_version_id=published.current_version_id or "",
                target_atom_id=draft_atom.id,
                type="required",
                rationale="指向草稿的依赖不应返回",
            )
        )
        session.commit()

        actor = _admin_actor()
        solution = ai_requirement_tools.get_asset_detail(
            session, actor, tier="solution", code="SOL-ACTIVE"
        )
        module = ai_requirement_tools.get_asset_detail(
            session, actor, tier="module", code="MOD-ACTIVE"
        )
        for tier, code in (("solution", "SOL-DRAFT"), ("module", "MOD-DRAFT")):
            with pytest.raises(ValueError):
                ai_requirement_tools.get_asset_detail(session, actor, tier=tier, code=code)
        dependencies = ai_requirement_tools.get_atom_dependencies(
            session, actor, atom_codes=["REQ-PUB"]
        )
        search = ai_requirement_tools.search_standard_assets(
            session, actor, query="草稿", tier="all", limit=15
        )
    assert [row["code"] for row in solution["modules"]] == ["MOD-ACTIVE"]
    assert [row["code"] for row in module["features"]] == ["REQ-PUB"]
    assert dependencies["dependencies"] == []
    search_codes = {
        row["code"]
        for rows in (search["solutions"], search["modules"], search["atoms"])
        for row in rows
    }
    assert search_codes.isdisjoint({"SOL-DRAFT", "MOD-DRAFT", "REQ-DRAFT"})


def test_standard_asset_search_tokenizes_chinese_without_spaces(client):
    """L1/L2 检索与 L3 同为中文切词口径：无空格长句也能命中。"""
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        session.add(
            IndustrySolution(
                tenant_id=tenant.id,
                industry_name="电商",
                code="SOL-ORDER",
                name="订单 管理",
                status="active",
            )
        )
        session.add(
            IndustrySolution(
                tenant_id=tenant.id,
                industry_name="冷链",
                code="SOL-COLD",
                name="冷库温控巡检",
                status="active",
            )
        )
        session.add(
            ModuleVariant(
                tenant_id=tenant.id,
                code="MOD-STOCK",
                name="库存盘点",
                status="active",
            )
        )
        session.commit()
        actor = _admin_actor()
        order = ai_requirement_tools.search_standard_assets(
            session, actor, query="订单管理", tier="solution"
        )
        cold = ai_requirement_tools.search_standard_assets(
            session, actor, query="冷库温控巡检方案", tier="solution"
        )
        stock = ai_requirement_tools.search_standard_assets(
            session, actor, query="客户说再加一个库存盘点功能", tier="module"
        )
    assert [row["code"] for row in order["solutions"]] == ["SOL-ORDER"]
    assert [row["code"] for row in cold["solutions"]] == ["SOL-COLD"]
    assert [row["code"] for row in stock["modules"]] == ["MOD-STOCK"]
    assert {"module_count", "item_count", "total_hours"} <= set(order["solutions"][0])
    assert {"item_count", "total_hours"} <= set(stock["modules"][0])


def test_execute_tool_dispatches_every_read_only_tool(client):
    """Python 分发名单与 Node 注册名单一致，五个工具都能落到真实执行。"""
    project = _project(client)
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        _seed_atom_for_tenant(session, tenant.id, "REQ-DISPATCH", "分发验证")
        session.commit()
        actor = _admin_actor()
        assert set(ai_requirement_tools.READ_ONLY_TOOL_NAMES) == {
            "search_standard_assets",
            "get_asset_detail",
            "get_atom_dependencies",
            "inspect_project_scope",
            "read_project_memories",
        }
        results = {
            name: ai_requirement_tools.execute_tool(
                session,
                actor,
                project["id"],
                name,
                {
                    "search_standard_assets": {"query": "分发验证", "tier": "atom"},
                    "get_asset_detail": {"tier": "atom", "code": "REQ-DISPATCH"},
                    "get_atom_dependencies": {"atom_codes": ["REQ-DISPATCH"]},
                    "inspect_project_scope": {},
                    "read_project_memories": {"limit": 5},
                }[name],
            )
            for name in ai_requirement_tools.READ_ONLY_TOOL_NAMES
        }
    assert set(results) == set(ai_requirement_tools.READ_ONLY_TOOL_NAMES)
    assert all(isinstance(data, dict) for data in results.values())


def test_tool_results_are_clipped_by_character_budget(client):
    """经 execute_tool 返回的字符串溢出与列表溢出都不超过字符预算。"""
    project = _project(client)
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        atom = Atom(
            tenant_id=tenant.id,
            code="REQ-LONG",
            name="超长说明",
            module_path="裁剪/验证",
            status="published",
        )
        session.add(atom)
        session.flush()
        version = AtomVersion(
            tenant_id=tenant.id,
            atom_id=atom.id,
            semver="1.0.0",
            status="published",
            statement="长" * 7000,
            content_hash="hash-long",
            estimate={"backend": 1},
        )
        session.add(version)
        session.flush()
        atom.current_version_id = version.id
        session.add(atom)
        for index in range(120):
            session.add(
                ProjectRequirement(
                    tenant_id=tenant.id,
                    project_id=project["id"],
                    code=f"R-CLIP-{index:03d}",
                    name=f"裁剪需求{index}" + "x" * 20,
                    custom_module_path="裁剪/模块",
                )
            )
        session.commit()
        actor = _admin_actor()
        atom_detail = ai_requirement_tools.execute_tool(
            session, actor, project["id"], "get_asset_detail", {"tier": "atom", "code": "REQ-LONG"}
        )
        scope = ai_requirement_tools.execute_tool(
            session, actor, project["id"], "inspect_project_scope", {}
        )
    assert atom_detail["truncated"] is True
    assert atom_detail["description"].endswith(ai_requirement_tools.TRUNCATION_MARK)
    assert scope["truncated"] is True and scope["omitted_count"] > 0
    for payload in (atom_detail, scope):
        assert (
            len(json.dumps(payload, ensure_ascii=False))
            <= ai_requirement_tools.MAX_TOOL_RESULT_CHARS
        )
    assert scope["requirements"]


def test_search_atoms_discard_deprecated_atoms_and_draft_versions(client):
    """A: 已弃用原子即使留着已发布版本也不回传；检索行指向草稿版本同样丢弃。"""
    from app.services import search_service
    from app.services.search_service_reindex import reindex_atom

    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        leaked = Atom(
            tenant_id=tenant.id,
            code="REQ-DEP-DRAFT",
            name="旧版草稿泄漏",
            module_path="检索/版本",
            status="deprecated",
        )
        session.add(leaked)
        session.flush()
        leaked_version = AtomVersion(
            tenant_id=tenant.id,
            atom_id=leaked.id,
            semver="1.0.0",
            status="draft",
            statement="草稿版本正文不得外泄",
            content_hash="hash-dep-draft",
            estimate={"backend": 99},
            rules=["草稿版本规则"],
        )
        session.add(leaked_version)
        session.flush()
        leaked.current_version_id = leaked_version.id
        session.add(leaked)
        session.flush()
        reindex_atom(session, leaked.id)

        kept = Atom(
            tenant_id=tenant.id,
            code="REQ-DEP-PUB",
            name="旧版已发布",
            module_path="检索/版本",
            status="published",
        )
        session.add(kept)
        session.flush()
        kept_version = AtomVersion(
            tenant_id=tenant.id,
            atom_id=kept.id,
            semver="1.0.0",
            status="published",
            statement="已发布版本正文",
            content_hash="hash-dep-pub",
            estimate={"backend": 3},
        )
        session.add(kept_version)
        session.flush()
        kept.current_version_id = kept_version.id
        session.add(kept)
        session.flush()
        reindex_atom(session, kept.id)

        # 已弃用但还钉着已发布版本的原子：检索能搜到，工具层必须排除。
        dropped = Atom(
            tenant_id=tenant.id,
            code="REQ-DEP-OLD",
            name="旧版已弃用",
            module_path="检索/版本",
            status="deprecated",
        )
        session.add(dropped)
        session.flush()
        dropped_version = AtomVersion(
            tenant_id=tenant.id,
            atom_id=dropped.id,
            semver="1.0.0",
            status="published",
            statement="弃用原子的已发布正文",
            content_hash="hash-dep-old",
            estimate={"backend": 5},
        )
        session.add(dropped_version)
        session.flush()
        dropped.current_version_id = dropped_version.id
        session.add(dropped)
        session.flush()
        reindex_atom(session, dropped.id)
        session.commit()
        tenant_id = tenant.id

    with Session(engine) as session:
        # 先证明检索行确实带着草稿正文进入了 include_drafts=False 的结果集。
        _, raw_hits, _ = search_service.search(
            session, tenant_id=tenant_id, q="旧版草稿泄漏", limit=10
        )
        assert [hit["code"] for hit in raw_hits] == ["REQ-DEP-DRAFT"]
        # 检索层也能搜到已弃用原子（search 本身口径含 deprecated），
        # 才能证明下面的排除是工具终检做的，而不是检索没搜到。
        _, dep_hits, _ = search_service.search(
            session, tenant_id=tenant_id, q="旧版已弃用", limit=10
        )
        assert [hit["code"] for hit in dep_hits] == ["REQ-DEP-OLD"]
        search = ai_requirement_tools.search_standard_assets(
            session, _admin_actor(), query="旧版", tier="atom", limit=10
        )
    assert [row["code"] for row in search["atoms"]] == ["REQ-DEP-PUB"]
    assert search["atoms"][0]["hours"] == 3.0
    assert search["atoms"][0]["summary"] == "已发布版本正文"


def test_inspect_project_scope_hides_rules_of_a_pinned_draft_version(client):
    """B: 需求钉住草稿版本时，草稿规则原文不能经项目范围工具外泄。"""
    project = _project(client)
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        atom = Atom(
            tenant_id=tenant.id,
            code="REQ-PIN-DRAFT",
            name="钉住草稿版本",
            module_path="项目/钉住",
            status="published",
        )
        session.add(atom)
        session.flush()
        published = AtomVersion(
            tenant_id=tenant.id,
            atom_id=atom.id,
            semver="1.0.0",
            status="published",
            statement="已发布说明",
            content_hash="hash-pin-pub",
            rules=["已发布规则"],
            estimate={"backend": 1},
        )
        session.add(published)
        session.flush()
        atom.current_version_id = published.id
        session.add(atom)
        session.flush()
        draft = AtomVersion(
            tenant_id=tenant.id,
            atom_id=atom.id,
            semver="1.1.0",
            status="draft",
            statement="草稿说明",
            content_hash="hash-pin-draft",
            rules=["草稿版本规则原文"],
            estimate={"backend": 9},
        )
        session.add(draft)
        session.flush()
        session.add(
            ProjectRequirement(
                tenant_id=tenant.id,
                project_id=project["id"],
                code="R-PIN-DRAFT",
                name="钉住草稿版本的需求",
                atom_version_id=draft.id,
                custom_module_path="自定义/模块",
                status="included",
            )
        )
        session.commit()

    with Session(engine) as session:
        scope = ai_requirement_tools.inspect_project_scope(session, _admin_actor(), project["id"])
    row = next(item for item in scope["requirements"] if item["code"] == "R-PIN-DRAFT")
    assert row["rules"] == []
    assert row["module_path"] == "自定义/模块"
    assert "草稿版本规则原文" not in json.dumps(scope, ensure_ascii=False)


def _seed_summary_catalog(session: Session) -> None:
    """30 个方案 × 2 个模块 × 3 个功能，含草稿模块、草稿功能与草稿版本。"""
    tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
    for index in range(30):
        matched = index < 3
        solution = IndustrySolution(
            tenant_id=tenant.id,
            industry_name="汇总行业",
            code=f"SOL-AGG-{index:02d}",
            name=f"汇总核对方案{index:02d}" if matched else f"批量方案{index:02d}",
            description="汇总核对" if matched else "批量目录",
            status="active",
        )
        session.add(solution)
        session.flush()
        for slot in range(2):
            module = ModuleVariant(
                tenant_id=tenant.id,
                code=f"MOD-AGG-{index:02d}-{slot}",
                name=(
                    f"汇总核对模块{index:02d}-{slot}" if matched else f"批量模块{index:02d}-{slot}"
                ),
                status="draft" if index == 1 and slot == 1 else "active",
            )
            session.add(module)
            session.flush()
            session.add(
                SolutionModuleBinding(
                    tenant_id=tenant.id,
                    solution_id=solution.id,
                    module_variant_id=module.id,
                    sort_order=slot,
                )
            )
        published = _seed_atom_for_tenant(
            session, tenant.id, f"REQ-AGG-{index:02d}-P", "已发布功能"
        )
        draft_atom = _seed_atom_for_tenant(
            session, tenant.id, f"REQ-AGG-{index:02d}-D", "草稿功能", published=False
        )
        draft_version_atom = _seed_atom_for_tenant(
            session, tenant.id, f"REQ-AGG-{index:02d}-V", "草稿版本功能", published=False
        )
        draft_version_atom.status = "published"
        session.add(draft_version_atom)
        variants = session.exec(
            select(ModuleVariant).where(
                col(ModuleVariant.code).in_([f"MOD-AGG-{index:02d}-0", f"MOD-AGG-{index:02d}-1"])
            )
        ).all()
        for module in variants:
            for atom in (published, draft_atom, draft_version_atom):
                session.add(
                    ModuleVariantItem(
                        tenant_id=tenant.id,
                        module_variant_id=module.id,
                        atom_id=atom.id,
                        atom_version_id=atom.current_version_id or "",
                        feature_group="汇总",
                    )
                )
        session.flush()
    session.commit()


def test_search_summaries_are_published_only_shared_with_detail_and_bounded(client):
    """D: 汇总只算已发布内容、与详情同口径，查询次数不随目录规模增长。"""
    with Session(engine) as session:
        _seed_summary_catalog(session)

    statements: list[str] = []

    def before_execute(_conn, _cursor, statement, _parameters, _context, _many):
        statements.append(statement)

    with Session(engine) as session:
        actor = _admin_actor()
        event.listen(engine, "before_cursor_execute", before_execute)
        try:
            search = ai_requirement_tools.search_standard_assets(
                session, actor, query="汇总核对", tier="all", limit=15
            )
        finally:
            event.remove(engine, "before_cursor_execute", before_execute)
        solution_detail = ai_requirement_tools.get_asset_detail(
            session, actor, tier="solution", code="SOL-AGG-00"
        )
        module_detail = ai_requirement_tools.get_asset_detail(
            session, actor, tier="module", code="MOD-AGG-00-0"
        )

    assert len(statements) <= 25
    solutions = {row["code"]: row for row in search["solutions"]}
    modules = {row["code"]: row for row in search["modules"]}
    assert {"SOL-AGG-00", "SOL-AGG-01", "SOL-AGG-02"} <= set(solutions)
    assert solutions["SOL-AGG-00"]["module_count"] == 2
    assert solutions["SOL-AGG-00"]["item_count"] == 2
    assert solutions["SOL-AGG-00"]["total_hours"] == 4.0
    # 草稿模块不计入方案汇总。
    assert solutions["SOL-AGG-01"]["module_count"] == 1
    assert solutions["SOL-AGG-01"]["item_count"] == 1
    assert solutions["SOL-AGG-01"]["total_hours"] == 2.0
    # 草稿模块不出现在 L2 检索结果里；启用的模块只算已发布功能。
    assert "MOD-AGG-01-1" not in modules
    assert modules["MOD-AGG-00-0"]["item_count"] == 1
    assert modules["MOD-AGG-00-0"]["total_hours"] == 2.0
    # search 汇总与详情同口径。
    assert solution_detail["module_count"] == solutions["SOL-AGG-00"]["module_count"]
    assert solution_detail["item_count"] == solutions["SOL-AGG-00"]["item_count"]
    assert solution_detail["total_hours"] == solutions["SOL-AGG-00"]["total_hours"]
    assert module_detail["item_count"] == modules["MOD-AGG-00-0"]["item_count"]
    assert module_detail["total_hours"] == modules["MOD-AGG-00-0"]["total_hours"]
    assert module_detail["item_count"] == len(module_detail["features"]) == 1


def test_python_and_node_read_only_tool_names_match():
    """K: Node 注册名单与 Python 分发名单必须同一份，跨端对账。"""
    protocol = (
        Path(__file__).resolve().parents[2]
        / "agents"
        / "requirement-agent"
        / "src"
        / "requirement-protocol.js"
    )
    source = protocol.read_text(encoding="utf-8")
    block = re.search(r"READ_ONLY_TOOL_NAMES\s*=\s*Object\.freeze\(\[(.*?)\]\)", source, re.S)
    assert block is not None, "未找到 READ_ONLY_TOOL_NAMES 导出"
    node_names = re.findall(r"['\"]([a-z_]+)['\"]", block.group(1))
    assert tuple(node_names) == ai_requirement_tools.READ_ONLY_TOOL_NAMES


def test_parse_model_reply_caps_questions_at_four():
    """每轮澄清追问最多保留 4 条，且全部规范化为结构化问题字典。"""
    parsed = parse_model_reply(
        {"data": {"reply": "已核对", "questions": ["一问", "二问", "三问", "四问", "五问"]}},
        "test-model",
    )
    assert parsed.questions == [
        {"question": "一问", "why": None, "options": [], "required": True},
        {"question": "二问", "why": None, "options": [], "required": True},
        {"question": "三问", "why": None, "options": [], "required": True},
        {"question": "四问", "why": None, "options": [], "required": True},
    ]


def test_solution_summary_excludes_optional_features_disabled_in_that_solution(client):
    """A: 方案汇总排除该方案已关闭的可选功能；模块语境不变，多方案各算各的。"""
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        optional = _seed_atom_for_tenant(session, tenant.id, "REQ-DIS-OPT", "可选功能")
        required = _seed_atom_for_tenant(session, tenant.id, "REQ-DIS-REQ", "必选功能")
        session.flush()
        module = ModuleVariant(
            tenant_id=tenant.id, code="MOD-DIS", name="关闭口径模块", status="active"
        )
        session.add(module)
        session.flush()
        for atom, mode in ((optional, "optional"), (required, "required")):
            session.add(
                ModuleVariantItem(
                    tenant_id=tenant.id,
                    module_variant_id=module.id,
                    atom_id=atom.id,
                    atom_version_id=atom.current_version_id or "",
                    feature_group="默认",
                    requirement_mode=mode,
                )
            )
        strict = IndustrySolution(
            tenant_id=tenant.id,
            industry_name="关闭口径",
            code="SOL-DIS-STRICT",
            name="关闭可选方案",
            status="active",
            disabled_atom_codes=["req-dis-opt"],
        )
        open_solution = IndustrySolution(
            tenant_id=tenant.id,
            industry_name="关闭口径",
            code="SOL-DIS-OPEN",
            name="保留可选方案",
            status="active",
        )
        session.add_all([strict, open_solution])
        session.flush()
        for solution, order in ((strict, 0), (open_solution, 1)):
            session.add(
                SolutionModuleBinding(
                    tenant_id=tenant.id,
                    solution_id=solution.id,
                    module_variant_id=module.id,
                    sort_order=order,
                )
            )
        session.commit()
        actor = _admin_actor()
        strict_search = ai_requirement_tools.search_standard_assets(
            session, actor, query="关闭可选方案", tier="solution"
        )
        open_search = ai_requirement_tools.search_standard_assets(
            session, actor, query="保留可选方案", tier="solution"
        )
        strict_detail = ai_requirement_tools.get_asset_detail(
            session, actor, tier="solution", code="SOL-DIS-STRICT"
        )
        open_detail = ai_requirement_tools.get_asset_detail(
            session, actor, tier="solution", code="SOL-DIS-OPEN"
        )
        module_detail = ai_requirement_tools.get_asset_detail(
            session, actor, tier="module", code="MOD-DIS"
        )

    strict_row = next(row for row in strict_search["solutions"] if row["code"] == "SOL-DIS-STRICT")
    open_row = next(row for row in open_search["solutions"] if row["code"] == "SOL-DIS-OPEN")
    # 方案语境：strict 排除已关闭的可选功能，只算必选功能。
    assert (strict_row["item_count"], strict_row["total_hours"]) == (1, 2.0)
    assert (strict_detail["item_count"], strict_detail["total_hours"]) == (1, 2.0)
    assert (
        strict_detail["modules"][0]["item_count"],
        strict_detail["modules"][0]["total_hours"],
    ) == (1, 2.0)
    # 同一模块，另一个方案没有关闭它，两条都算。
    assert (open_row["item_count"], open_row["total_hours"]) == (2, 4.0)
    assert (open_detail["item_count"], open_detail["total_hours"]) == (2, 4.0)
    assert open_detail["modules"][0]["item_count"] == 2
    # 模块语境没有方案上下文，按模块全部已发布功能算。
    assert (module_detail["item_count"], module_detail["total_hours"]) == (2, 4.0)
    assert len(module_detail["features"]) == 2
