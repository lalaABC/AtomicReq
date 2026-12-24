"""Project lock/review/contract API regressions.

These tests use the normal HTTP API and the isolated PostgreSQL database from
conftest; they never call the review service directly.
"""

import zipfile
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from typing import Any, cast

import pytest
from app.core.actor import ROLE_ADMIN, Actor
from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import (
    AgentAssemblyRun,
    AppUser,
    Baseline,
    ProjectRequirement,
    ProjectReview,
    Tenant,
)
from app.prototype import paths
from app.services import audit_service, closure_review_service
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from docx import Document
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy.orm.attributes import flag_modified
from sqlmodel import Session, select

from document_generation_helpers import archive_writer


def _atom_payload(code: str, name: str, estimate: dict[str, float]) -> dict:
    return {
        "code": code,
        "name": name,
        "statement": f"{name}的完整需求描述。",
        "module_path": "合同/评审",
        "scope": {"terminals": ["管理后台"], "roles": ["运营"]},
        "rules": ["规则一"],
        "estimate": estimate,
        "acceptance": [{"scenario": f"{name}主流程", "then": "成功", "category": "main"}],
    }


def _create_published_atom(client: TestClient, code: str = "REQ-REVIEW-ORDER") -> dict:
    atom = client.post(
        "/api/v1/atoms",
        json=_atom_payload(
            code,
            "订单评审",
            {"product": 1, "design": 0, "frontend": 1, "backend": 2, "test": 1},
        ),
    )
    assert atom.status_code == 200, atom.text
    version_id = atom.json()["current_version"]["id"]
    assert client.post(f"/api/v1/atoms/versions/{version_id}/publish").status_code == 200
    return atom.json()


def _pass_closure(project_id: str) -> None:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        actor = Actor(user_id="dev-admin", tenant_id=tenant.id, role=ROLE_ADMIN)
        scope = closure_review_service.build_scope(session, actor, project_id)
        session.add(
            audit_service.record(
                session,
                actor,
                object_type=CLOSURE_REVIEW_OBJECT_TYPE,
                object_id=project_id,
                action="reviewed",
                after={
                    "scope_hash": canonical_hash(scope),
                    "verdict": "closed",
                    "summary": "测试前置闭环通过。",
                    "issues": [],
                    "model": "test/closure",
                    "round": 1,
                    "waived_count": 0,
                },
            )
        )
        session.commit()


def _project_with_requirement(
    client: TestClient,
    *,
    code: str = "P-REVIEW-001",
    atom_client: TestClient | None = None,
    overrides: list | None = None,
) -> tuple[dict, dict]:
    atom = _create_published_atom(atom_client or client)
    project = client.post(
        "/api/v1/projects",
        json={"code": code, "name": "合同评审项目", "department": "产品部"},
    )
    assert project.status_code == 200, project.text
    row = client.post(
        f"/api/v1/projects/{project.json()['id']}/requirements",
        json={
            "code": "R-REVIEW-001",
            "atom_version_id": atom["current_version"]["id"],
            "acceptance_overrides": overrides or [],
        },
    )
    assert row.status_code == 200, row.text
    _pass_closure(project.json()["id"])
    return project.json(), row.json()


def _login_client(email: str, password: str) -> TestClient:
    test_client = TestClient(app)
    response = test_client.post(
        "/api/v1/auth/login",
        json={"tenant_code": "default", "email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    test_client.headers.update({"Authorization": f"Bearer {response.json()['access_token']}"})
    return test_client


def _make_reviewer() -> TestClient:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        session.add(
            AppUser(
                tenant_id=tenant.id,
                email="reviewer@test.local",
                display_name="Reviewer Tester",
                hashed_password=hash_password("reviewer123"),
                role="reviewer",
                department="产品部",
            )
        )
        session.commit()
    return _login_client("reviewer@test.local", "reviewer123")


def _word_xml(response):
    assert response.is_success, response.text
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        return archive.read("word/document.xml").decode()


def test_internal_word_pins_approved_r2_while_r3_is_editable(client, bd_client):
    atom = client.post(
        "/api/v1/atoms", json=_atom_payload("REQ-WORD", "商品登记", {"backend": 2})
    ).json()
    project = client.post("/api/v1/projects", json={"code": "P-WORD", "name": "批准工时"}).json()
    path = f"/api/v1/projects/{project['id']}"
    row = client.post(
        path + "/requirements",
        json={"code": "R-WORD", "atom_version_id": atom["current_version"]["id"]},
    ).json()
    _pass_closure(project["id"])
    first = client.post(path + "/reviews", json={}).json()
    assert client.post(path + f"/reviews/{first['id']}/reject", json={"comment": "补充"}).is_success
    second = client.post(path + "/reviews", json={}).json()
    review = path + f"/reviews/{second['id']}"
    assert client.get(review + "/internal-word").status_code == 409
    approved = client.post(
        review + "/approve",
        json={
            "adjustments": [
                {"requirement_id": row["id"], "estimate": {"product": 5}, "reason": "复核"}
            ]
        },
    ).json()
    assert (
        client.post(review + "/revision").json()["revision"] == 3
        and client.patch(
            path + "/requirements/" + row["id"], json={"name": "R3草稿专属", "variant_config": {}}
        ).is_success
    )
    before = client.get(path).json()
    assert (
        before["revision"] == 3
        and before["total_hours"] == 2
        and approved["total_hours_after"] == 7
    )
    audit_path = "/api/v1/audit-events?object_id=" + second["id"]
    audit_before = client.get(audit_path).json()
    response = client.get(
        review + "/internal-word", params={"version": 2, "approved_hash": approved["approved_hash"]}
    )
    xml = _word_xml(response)
    assert (
        all(
            text in xml
            for text in (
                "R2",
                "7.00",
                "产品 5.00",
                "设计 0.00",
                "前端 0.00",
                "后端 2.00",
                "测试 0.00",
            )
        )
        and "R3草稿专属" not in xml
        and response.headers["x-review-hash"] == approved["approved_hash"]
        and response.headers["x-baseline-hash"] == approved["baseline_hash"]
        and response.headers["x-review-version"] == "R2"
        and client.get(path).json() == before
        and client.get(audit_path).json() == audit_before
        and bd_client.get(review + "/internal-word").status_code == 404
    )
    for params, code in (
        ({"version": 3}, "REVIEW_VERSION_MISMATCH"),
        ({"approved_hash": "0" * 64}, "REVIEW_SNAPSHOT_MISMATCH"),
    ):
        mismatch = client.get(review + "/internal-word", params=params)
        assert mismatch.status_code == 409 and mismatch.json()["error"]["code"] == code
    with Session(engine) as session:
        stored = session.get(ProjectReview, second["id"])
        assert stored is not None
        snapshot = deepcopy(stored.approved_snapshot)
        snapshot["requirements"][0].pop("estimate")
        stored.approved_snapshot = snapshot
        stored.approved_hash = canonical_hash(snapshot)
        session.commit()
    incomplete = client.get(review + "/internal-word")
    assert (
        incomplete.status_code == 409
        and incomplete.json()["error"]["code"] == "REVIEW_ESTIMATE_INCOMPLETE"
        and client.get(audit_path).json() == audit_before
    )
    with Session(engine) as session:
        stored = session.get(ProjectReview, second["id"])
        assert stored is not None
        stored.approved_snapshot = {}
        session.commit()
    missing = client.get(review + "/internal-word")
    assert (
        missing.status_code == 409
        and missing.json()["error"]["code"] == "REVIEW_SNAPSHOT_MISSING"
        and client.get(path + "/reviews").json()[0]["id"] == second["id"]
    )
    detail = client.get(review).json()
    assert (
        detail["snapshot_diagnostic"]["code"] == "REVIEW_SNAPSHOT_MISSING"
        and detail["approved_snapshot"] is None
        and detail["adjustments"][0]["after_hours"] == 5
    )


def test_r2_and_r3_word_each_require_the_selected_approvals_hours_and_hash(client):
    project, requirement = _project_with_requirement(client)
    path = f"/api/v1/projects/{project['id']}/reviews"
    first = client.post(path, json={}).raise_for_status().json()
    client.post(f"{path}/{first['id']}/reject", json={"comment": "复核"}).raise_for_status()
    second = client.post(path, json={}).raise_for_status().json()
    second_path = f"{path}/{second['id']}"
    r2 = client.post(second_path + "/approve", json={}).raise_for_status().json()
    client.post(second_path + "/revision").raise_for_status()
    third = client.post(path, json={}).raise_for_status().json()
    third_path = f"{path}/{third['id']}"
    change = {"requirement_id": requirement["id"], "estimate": {"design": 2}, "reason": "复核设计"}
    r3 = (
        client.post(third_path + "/approve", json={"adjustments": [change]})
        .raise_for_status()
        .json()
    )
    for selected, other, version, total, design in ((r2, r3, 2, 5, 0), (r3, r2, 3, 7, 2)):
        url = f"{path}/{selected['id']}/internal-word"
        response = client.get(
            url, params={"version": version, "approved_hash": selected["approved_hash"]}
        )
        xml = _word_xml(response)
        assert f"R{version} 已批准内部版" in xml and f"批准总工时：{total:.2f} h" in xml
        assert f"设计 {design:.2f}" in xml and selected["approved_hash"] in xml
        assert response.headers["x-review-hash"] == selected["approved_hash"]
        swapped = client.get(
            url, params={"version": version, "approved_hash": other["approved_hash"]}
        )
        assert (
            swapped.status_code == 409
            and swapped.json()["error"]["code"] == "REVIEW_SNAPSHOT_MISMATCH"
        )


_REVIEW_ESTIMATE = {"product": 1, "design": 0, "frontend": 1, "backend": 2, "test": 1}


@pytest.mark.parametrize(
    "row_patch,summary_patch,record_total,field",
    [
        pytest.param(
            {"estimate": {"product": 5}},
            {"totals": {"product": 5}},
            5,
            "estimate",
            id="sparse-five-hours",
        ),
        *[
            pytest.param(
                {
                    "estimate": {
                        key: value for key, value in _REVIEW_ESTIMATE.items() if key != role
                    }
                },
                {},
                5,
                "estimate",
                id=f"missing-estimate-{role}",
            )
            for role in _REVIEW_ESTIMATE
        ],
        pytest.param({"estimate": {}}, {}, 5, "estimate", id="empty-estimate"),
        pytest.param({"estimate": None}, {}, 5, "estimate", id="missing-estimate"),
        pytest.param({"estimate_total": None}, {}, 5, "estimate_total", id="missing-subtotal"),
        pytest.param({}, {"totals": None}, 5, "totals", id="missing-totals"),
        *[
            pytest.param(
                {},
                {"totals": {key: hours for key, hours in _REVIEW_ESTIMATE.items() if key != role}},
                5,
                "totals",
                id=f"missing-total-{role}",
            )
            for role in _REVIEW_ESTIMATE
        ],
        *[
            pytest.param(
                {},
                {"totals": {**_REVIEW_ESTIMATE, role: hours + 1}},
                5,
                "totals",
                id=f"wrong-total-{role}",
            )
            for role, hours in _REVIEW_ESTIMATE.items()
        ],
        pytest.param({}, {}, None, "total_hours_after", id="absent-approval-record-total"),
        pytest.param({}, {"total_hours": None}, 5, "total_hours", id="missing-grand-total"),
        pytest.param({"estimate_total": 4}, {}, 5, "estimate_total", id="wrong-subtotal"),
        pytest.param(
            {},
            {"totals": {"product": 2, "design": 0, "frontend": 1, "backend": 1, "test": 1}},
            5,
            "totals",
            id="wrong-role-with-equal-grand-total",
        ),
        pytest.param(
            {},
            {"totals": {"product": True, "design": 0, "frontend": 1, "backend": 2, "test": 1}},
            5,
            "totals",
            id="boolean-role-total",
        ),
        pytest.param({}, {"total_hours": 4}, 5, "total_hours", id="wrong-grand-total"),
        pytest.param({}, {}, 4, "total_hours_after", id="wrong-approval-record"),
    ],
)
def test_hour_bearing_documents_reject_incomplete_or_inconsistent_approved_hours(
    client, row_patch, summary_patch, record_total, field
):
    project, _ = _project_with_requirement(client)
    path = f"/api/v1/projects/{project['id']}"
    _pass_closure(project["id"])
    first = client.post(path + "/reviews", json={}).raise_for_status().json()
    client.post(f"{path}/reviews/{first['id']}/reject", json={"comment": "补核"}).raise_for_status()
    review = client.post(path + "/reviews", json={}).raise_for_status().json()
    selected = f"{path}/reviews/{review['id']}"
    approved = client.post(selected + "/approve", json={}).raise_for_status().json()
    assert (
        approved["version"] == 2
        and approved["total_hours_after"] == 5
        and client.post(selected + "/revision").raise_for_status().json()["revision"] == 3
    )

    with Session(engine) as session:
        stored = session.get(ProjectReview, review["id"])
        assert stored is not None
        snapshot = deepcopy(stored.approved_snapshot)
        for target, patch in ((snapshot["requirements"][0], row_patch), (snapshot, summary_patch)):
            for key, value in patch.items():
                if value is None:
                    del target[key]
                else:
                    target[key] = value
        stored.total_hours_after = record_total
        stored.approved_snapshot = snapshot
        flag_modified(stored, "approved_snapshot")
        stored.approved_hash = digest = canonical_hash(snapshot)
        session.commit()

    for document in ("internal-word", "contract"):
        response = client.get(
            f"{selected}/{document}", params={"version": 2, "approved_hash": digest}
        )
        assert response.status_code == 409, (document, response.status_code)
        error = response.json()["error"]
        assert error["code"] == "REVIEW_ESTIMATE_INCOMPLETE" and "R2" in error["message"]
        assert error.get("details", {}).get("field") == field, error


def test_sparse_estimate_cannot_leave_a_new_approval_unexportable_and_unrepairable(client):
    atom = (
        client.post(
            "/api/v1/atoms", json=_atom_payload("REQ-SINGLE-ROLE", "只提供开发工时", {"backend": 2})
        )
        .raise_for_status()
        .json()
    )
    project = (
        client.post("/api/v1/projects", json={"code": "P-SPARSE", "name": "稀疏岗位"})
        .raise_for_status()
        .json()
    )
    path = f"/api/v1/projects/{project['id']}"
    client.post(
        path + "/requirements",
        json={"code": "R-SPARSE", "atom_version_id": atom["current_version"]["id"]},
    ).raise_for_status()
    _pass_closure(project["id"])
    review = client.post(path + "/reviews", json={}).raise_for_status().json()
    selected = f"{path}/reviews/{review['id']}"
    decision = client.post(selected + "/approve", json={})
    if decision.status_code == 409:
        assert decision.json()["error"]["code"] == "REVIEW_ESTIMATE_INCOMPLETE"
        assert client.get(selected).raise_for_status().json()["status"] != "approved"
        client.get(path).raise_for_status()
        return
    assert decision.raise_for_status().json()["status"] == "approved"
    download = client.get(selected + "/internal-word")
    assert (
        download.status_code == 409
        and download.json()["error"]["details"]["field"] == "estimate"
        and client.get(selected).raise_for_status().json()["status"] == "approved"
    )
    workspace = client.get(path)
    reopen = client.post(selected + "/revision")
    observed = tuple(response.status_code for response in (decision, download, workspace, reopen))
    assert workspace.is_success and reopen.is_success, observed


def test_sparse_approved_hours_are_repairable_through_a_new_revision(client):
    """契约：稀疏工时被批准后，项目必须能被修复到可导出，而不是永久锁死。"""
    atom = (
        client.post(
            "/api/v1/atoms",
            json=_atom_payload("REQ-SINGLE-ROLE-FIX", "只提供开发工时", {"backend": 2}),
        )
        .raise_for_status()
        .json()
    )
    project = (
        client.post("/api/v1/projects", json={"code": "P-SPARSE-FIX", "name": "稀疏岗位修复"})
        .raise_for_status()
        .json()
    )
    path = f"/api/v1/projects/{project['id']}"
    row = (
        client.post(
            path + "/requirements",
            json={"code": "R-SPARSE-FIX", "atom_version_id": atom["current_version"]["id"]},
        )
        .raise_for_status()
        .json()
    )
    _pass_closure(project["id"])
    first = client.post(path + "/reviews", json={}).raise_for_status().json()
    selected = f"{path}/reviews/{first['id']}"
    client.post(selected + "/approve", json={}).raise_for_status()
    assert client.get(selected + "/internal-word").status_code == 409

    workspace = client.get(path).raise_for_status().json()
    assert workspace["approved_hours_diagnostic"]["code"] == "REVIEW_ESTIMATE_INCOMPLETE"
    listing = client.get("/api/v1/projects", params={"q": "P-SPARSE-FIX"}).raise_for_status()
    assert [item["id"] for item in listing.json()["items"]] == [project["id"]]

    reopened = client.post(selected + "/revision").raise_for_status().json()
    assert reopened["approved_hours_diagnostic"]["code"] == "REVIEW_ESTIMATE_INCOMPLETE"

    client.patch(
        f"{path}/requirements/{row['id']}",
        json={"estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 2, "test": 1}},
    ).raise_for_status()
    second = client.post(path + "/reviews", json={}).raise_for_status().json()
    client.post(f"{path}/reviews/{second['id']}/approve", json={}).raise_for_status()
    assert client.get(f"{path}/reviews/{second['id']}/internal-word").status_code == 200


def test_contract_projects_final_external_terms_and_keeps_previous_files(
    client, tmp_path, monkeypatch
):
    monkeypatch.setattr(paths, "DATA_ROOT", tmp_path)
    project, row = _project_with_requirement(client)
    path = f"/api/v1/projects/{project['id']}"
    updated = client.patch(
        path + "/requirements/" + row["id"],
        json={
            "project_rules": [
                {
                    "kind": "agent_assembly_confirmation",
                    "fields": [
                        "货号",
                        {"label": "内部备注", "visibility": "internal"},
                        {"label": "随访等级", "candidate_id": "cand_abc123"},
                        {"label": "临时客户分组", "source": "candidate"},
                    ],
                    "constraints": [
                        "唯一性规则待客户确认",
                        "product:create",
                        "客户原话：先保密；员工手机号不可外发",
                        "把紫色账簿放东柜",
                        "同一货号允许重复",
                    ],
                    "rules": [
                        {"type": "permission", "description": "保密授权对象"},
                        {"name": "候选草案", "status": "candidate"},
                    ],
                    "original_text": "私密证据，请把紫色账簿放东柜，下午再开票。",
                },
                {
                    "kind": "prototype_fields",
                    "fields": ["货号"],
                    "constraints": ["货号在公司内唯一", "同一货号禁止重复"],
                },
            ],
            "exclusions": ["待办：另行讨论"],
            "acceptance_overrides": [
                {"scenario": "校验重复货号", "then": "拒绝重复提交"},
                {"scenario": "待确认", "then": "过期预期"},
            ],
        },
    )
    assert updated.is_success, updated.text
    _pass_closure(project["id"])
    version = client.post(path + "/reviews", json={}).json()
    review = path + "/reviews/" + version["id"]
    assert client.post(review + "/approve", json={}).is_success
    xml = _word_xml(client.get(review + "/contract"))
    assert all(
        term in xml for term in ("货号在公司内唯一", "拒绝重复提交", "同一货号禁止重复")
    ) and all(
        term not in xml
        for term in (
            "待客户确认",
            "待办",
            "过期预期",
            "内部备注",
            "候选草案",
            "私密证据",
            "先保密",
            "员工手机号不可外发",
            "product:create",
            "保密授权对象",
            "随访等级",
            "临时客户分组",
            "紫色账簿",
            "同一货号允许重复",
            project["code"],
            row["code"],
        )
    )
    previous = next(Path(tmp_path).rglob("*.docx"))
    audit_path = "/api/v1/audit-events?object_id=" + version["id"]
    audit_before = client.get(audit_path).json()
    assert (
        audit_before[0]["after"]["filename"] == previous.name
        and client.get(review + "/contract", params={"version": 2}).status_code == 409
        and client.get(audit_path).json() == audit_before
    )
    previous.write_bytes(b"previously delivered evidence")
    assert (
        client.get(review + "/contract").is_success
        and previous.read_bytes() == b"previously delivered evidence"
        and len(list(tmp_path.rglob("*.docx"))) == 2
        and client.get(audit_path).json()[1:] == audit_before
    )


def test_customer_confirmation_word_pins_selected_scope_without_contract_hours(client, bd_client):
    project, row = _project_with_requirement(client)
    path = f"/api/v1/projects/{project['id']}"
    review = client.post(path + "/reviews", json={}).json()
    resource = path + "/reviews/" + review["id"]
    endpoint = resource + "/customer-word"
    assert client.get(endpoint).status_code == 409
    approved = client.post(resource + "/approve", json={}).json()
    assert (
        client.post(resource + "/revision").is_success
        and client.patch(
            path + "/requirements/" + row["id"], json={"name": "未批准的新名称"}
        ).is_success
    )
    audit = "/api/v1/audit-events?object_id=" + review["id"]
    before = client.get(audit).json()
    response = client.get(
        endpoint, params={"version": 1, "approved_hash": approved["approved_hash"]}
    )
    xml = _word_xml(response)
    assert (
        all(text in xml for text in ("客户确认版", "R1", "订单评审"))
        and all(text not in xml for text in ("工时", "合同技术附件", "未批准的新名称", row["code"]))
        and response.headers["x-review-hash"] == approved["approved_hash"]
        and client.get(endpoint, params={"version": 2}).status_code == 409
        and client.get(endpoint, params={"approved_hash": "0" * 64}).status_code == 409
        and bd_client.get(endpoint).status_code == 404
        and client.get(audit).json() == before
    )


def test_external_terms_resolve_final_key_and_exclude_candidate_shapes_and_quote_fragments(client):
    project, row = _project_with_requirement(client)
    path = f"/api/v1/projects/{project['id']}"
    terms = [
        "草拟时允许重复",
        {
            "kind": "agent_assembly_confirmation",
            "original_text": "月底先核对紫色账簿再签字，资料另放。",
            "fields": ["条码", {"label": "待选分组", "type": "candidate_field"}],
            "constraints": [
                {"key": "barcode", "description": "条码可以重复", "status": "confirmed"},
                {"key": "barcode", "description": "条码必须唯一", "status": "final"},
                "操作要求为核对紫色账簿再签字后封存",
                "发货日期必填",
                "托盘号：必填",
                "托盘号：选填",
                "仓管员允许更改税率",
                "仓管员不允许更改税率",
            ],
            "rules": ["unique"],
        },
    ]
    assert client.patch(
        path + "/requirements/" + row["id"], json={"project_rules": terms}
    ).is_success
    _pass_closure(project["id"])
    review = client.post(path + "/reviews", json={}).json()
    resource = path + "/reviews/" + review["id"]
    assert client.post(resource + "/approve", json={}).is_success
    projected = client.get(path).json()["requirements"][0]["customer_scope"]
    for content in [
        "\n".join(projected),
        _word_xml(client.get(resource + "/contract")),
        _word_xml(client.get(resource + "/customer-word")),
    ]:
        assert all(term in content for term in ("条码必须唯一", "发货日期必填", "条码"))
        assert all(
            term not in content
            for term in (
                "条码可以重复",
                "待选分组",
                "紫色账簿",
                "草拟时允许重复",
                "托盘号",
                "更改税率",
                "unique",
            )
        )


def test_confirmation_gate_locates_first_required_and_locks_only_once(client):
    project, _ = _project_with_requirement(client)
    path = f"/api/v1/projects/{project['id']}"
    with Session(engine) as session:
        tenant = session.exec(select(Tenant)).one()
        run = AgentAssemblyRun(
            project_id=project["id"],
            tenant_id=tenant.id,
            assistant_questions=["可选备注", "首个必答", "第二个必答"],
            question_decisions={"0": {"required": False}},
        )
        session.add(run)
        session.commit()
        run_id = run.id
    for index, remaining in [(1, 2), (2, 1)]:
        location = {"run_id": run_id, "index": index}
        state = client.get(path + "/confirmation-questions/state").json()
        assert state["unresolved_count"] == remaining and state["first_unresolved"] == location
        blocked = client.post(path + "/reviews", json={})
        assert blocked.status_code == 409
        assert blocked.json()["error"]["details"] == {
            "unresolved_count": remaining,
            "first_unresolved": location,
        }
        assert client.get(path + "/baselines").json() == []
        assert client.patch(
            path + f"/confirmation-questions/{run_id}/{index}", json={"answer": "业务确认"}
        ).is_success
    _pass_closure(project["id"])
    assert (
        client.post(path + "/reviews", json={}).is_success
        and client.post(path + "/reviews", json={}).status_code == 409
        and len(client.get(path + "/baselines").json()) == 1
        and client.get(path + "/reviews").json()[0]["confirmation_evidence"] == "recorded"
    )


@pytest.mark.parametrize("evidence", ["missing", "unknown"])
def test_historical_missing_confirmations_can_reopen_without_rewriting_old_review(client, evidence):
    project, _ = _project_with_requirement(client)
    path = f"/api/v1/projects/{project['id']}"
    review = client.post(path + "/reviews", json={}).json()
    resource = path + "/reviews/" + review["id"]
    assert client.post(resource + "/approve", json={}).is_success
    with Session(engine) as session:
        stored = session.get(ProjectReview, review["id"])
        assert stored is not None
        baseline = session.get(Baseline, review["baseline_id"])
        assert baseline is not None
        legacy = dict(baseline.snapshot)
        if evidence == "missing":
            del legacy["confirmation_questions"]
        else:
            legacy["confirmation_questions"] = [
                {"run_id": "old", "index": 0, "question": "已核实？", "answer": None}
            ]
        session.add(
            AgentAssemblyRun(
                project_id=project["id"],
                tenant_id=stored.tenant_id,
                assistant_questions=["需要重开核实？"],
            )
        )
        baseline.snapshot = stored.approved_snapshot = legacy
        baseline.content_hash = stored.baseline_hash = stored.approved_hash = canonical_hash(legacy)
        session.commit()
    old = client.get(resource).json()
    state = client.get(path + "/confirmation-questions/state").json()
    assert (
        state["confirmation_evidence"] == old["confirmation_evidence"] == evidence
        and client.get(path + "/reviews").json()[0]["confirmation_evidence"] == evidence
        and state["unresolved_count"] is None
        and state["first_unresolved"] is None
        and state["recovery_action"] == "reopen_revision"
        and client.get(path + "/confirmation-questions/state").json()["live_unresolved_count"] == 1
        and client.post(resource + "/revision").json()["revision"] == 2
    )
    blocked = client.post(path + "/reviews", json={})
    assert (
        blocked.status_code == 409
        and blocked.json()["error"]["details"]["unresolved_count"] == 1
        and client.get(resource).json() == old
    )


def test_submit_approve_export_and_duplicate_guards(client):
    project, requirement = _project_with_requirement(client)
    project_id = project["id"]
    hours = {"product": 2.25, "design": 3.5, "frontend": 4.75, "backend": 6.25, "test": 7.5}
    override = {
        "seq": 1,
        "scenario": "项目级验收覆盖",
        "given": "项目范围已核定",
        "when": "执行项目验收",
        "then": "项目级覆盖通过",
        "category": "main",
    }
    updated = client.patch(
        f"/api/v1/projects/{project_id}/requirements/{requirement['id']}",
        json={
            "acceptance_overrides": [override],
            "project_rules": [
                {
                    "kind": "agent_assembly_confirmation",
                    "fields": ["货号"],
                    "constraints": ["库温必填"],
                    "run_id": "内部轮次",
                    "original_text": "原话标记",
                    "permissions": ["product:create"],
                }
            ],
        },
    )
    assert updated.status_code == 200, updated.text
    _pass_closure(project_id)
    submitted = client.post(f"/api/v1/projects/{project_id}/reviews", json={"comment": "请核定"})
    assert submitted.status_code == 200, submitted.text
    review = submitted.json()
    assert (
        review["version"] == 1
        and review["status"] == "submitted"
        and review["total_hours_before"] == 5.0
    )

    duplicate_submit = client.post(f"/api/v1/projects/{project_id}/reviews", json={})
    assert (
        duplicate_submit.status_code == 409
        and duplicate_submit.json()["error"]["code"] == "REVIEW_ALREADY_SUBMITTED"
    )

    locked_edit = client.patch(
        f"/api/v1/projects/{project_id}/requirements/{client.get(f'/api/v1/projects/{project_id}').json()['requirements'][0]['id']}",
        json={"priority": "P0"},
    )
    assert (
        locked_edit.status_code == 409
        and locked_edit.json()["error"]["code"] == "PROJECT_REVIEW_LOCKED"
    )

    approved = client.post(
        f"/api/v1/projects/{project_id}/reviews/{review['id']}/approve",
        json={
            "comment": "组长核定",
            "adjustments": [
                {
                    "requirement_id": requirement["id"],
                    "estimate": hours,
                    "reason": "补充产品澄清与设计走查",
                }
            ],
        },
    )
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert (
        body["status"] == "approved"
        and body["total_hours_after"] == 24.25
        and len(body["adjustments"]) == 5
        and {item["role"] for item in body["adjustments"]} == set(hours)
        and body["approved_hash"] != body["baseline_hash"]
    )
    listed = client.get("/api/v1/projects").json()["items"]
    assert next(item for item in listed if item["id"] == project_id)["total_hours"] == 24.25
    with archive_writer() as writer:
        assembled = client.post(
            f"/api/v1/projects/{project_id}/documents/assemble",
            json={"template_key": "requirement_spec", "baseline_id": review["baseline_id"]},
        )
        writer.assert_called_once()
        assert writer.call_args.args[0]["hours"]["total"] == 24.25
    assert assembled.status_code == 200 and "项目级验收覆盖" in assembled.json()["markdown"]
    doc_row = client.get(f"/api/v1/documents/{assembled.json()['id']}").json()["rendered"][
        "sections"
    ][0]["requirement"]
    assert doc_row["estimate"] == hours and doc_row["estimate_total"] == 24.25

    duplicate_approve = client.post(
        f"/api/v1/projects/{project_id}/reviews/{review['id']}/approve", json={}
    )
    assert (
        duplicate_approve.status_code == 409
        and duplicate_approve.json()["error"]["code"] == "REVIEW_ALREADY_DECIDED"
    )

    # Mutating current requirements after approval must not change the locked attachment.
    with Session(engine) as session:
        req = session.exec(
            select(ProjectRequirement).where(ProjectRequirement.project_id == project_id)
        ).one()
        req.estimate = {"product": 99, "design": 99, "frontend": 99, "backend": 99, "test": 99}
        session.add(req)
        session.commit()

    downloaded = client.get(f"/api/v1/projects/{project_id}/reviews/{review['id']}/contract")
    assert (
        downloaded.status_code == 200
        and downloaded.headers["content-type"].startswith(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        and downloaded.headers["x-review-version"] == "R1"
        and downloaded.headers["x-review-hash"] == body["approved_hash"]
    )
    detail = client.get(f"/api/v1/projects/{project_id}").json()
    assert detail["revision_locked"] and detail["total_hours"] == 24.25
    row = detail["requirements"][0]
    assert (
        row["id"] == requirement["id"]
        and row["estimate"] == hours
        and client.get(f"/api/v1/projects/{project_id}/requirements").json() == [row]
        and client.patch(
            f"/api/v1/projects/{project_id}/requirements/{row['id']}", json={"name": "新范围"}
        ).status_code
        == 409
    )
    revision = client.post(f"/api/v1/projects/{project_id}/reviews/{review['id']}/revision")
    assert (
        revision.status_code == 200
        and revision.json()["revision"] == 2
        and client.get(f"/api/v1/projects/{project_id}").json()["total_hours"] == 24.25
        and client.patch(
            f"/api/v1/projects/{project_id}/requirements/{row['id']}", json={"name": "新范围"}
        ).status_code
        == 200
    )
    previous = client.get(f"/api/v1/projects/{project_id}/reviews/{review['id']}/contract")
    assert previous.headers["x-review-hash"] == body["approved_hash"]
    with zipfile.ZipFile(BytesIO(downloaded.content)) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    assert "24.25 h" in xml
    cells = Document(BytesIO(downloaded.content)).tables[0].rows[1].cells
    assert (
        [cell.text for cell in cells[1:]] == [f"{value:.2f}" for value in hours.values()]
        and "项目级验收覆盖" in xml
        and "99.00" not in xml
        and "补充产品澄清" not in xml
        and "货号" in xml
        and "库温必填" in xml
        and "R1" in xml
        and all(
            secret not in xml
            for secret in (
                body["approved_hash"],
                "原话标记",
                "内部轮次",
                "product:create",
                "run_id",
            )
        )
    )


def test_reviewer_role_and_bd_cannot_approve(client, bd_client):
    atom = _create_published_atom(client)
    with Session(engine) as session:
        bd_user = session.exec(select(AppUser).where(AppUser.email == "bd@test.local")).one()
    project = client.post(
        "/api/v1/projects",
        json={
            "code": "P-REVIEW-ROLE",
            "name": "合同评审角色项目",
            "department": "产品部",
            "owner_id": bd_user.id,
        },
    )
    assert project.status_code == 200, project.text
    project_id = project.json()["id"]
    requirement = bd_client.post(
        f"/api/v1/projects/{project_id}/requirements",
        json={"code": "R-REVIEW-ROLE", "atom_version_id": atom["current_version"]["id"]},
    )
    assert requirement.status_code == 200, requirement.text
    _pass_closure(project_id)
    submitted = bd_client.post(f"/api/v1/projects/{project_id}/reviews", json={})
    assert submitted.status_code == 200, submitted.text
    review_id = submitted.json()["id"]

    forbidden = bd_client.post(
        f"/api/v1/projects/{project_id}/reviews/{review_id}/approve", json={}
    )
    assert (
        forbidden.status_code == 403
        and forbidden.json()["error"]["code"] == "REVIEW_DECISION_FORBIDDEN"
    )

    reviewer = _make_reviewer()
    approved = reviewer.post(
        f"/api/v1/projects/{project_id}/reviews/{review_id}/approve", json={"comment": "通过"}
    )
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    reviewer.close()


def test_reject_then_resubmit_gets_next_version(client):
    project, _ = _project_with_requirement(client, code="P-REVIEW-REJECT")
    project_id = project["id"]
    first = client.post(f"/api/v1/projects/{project_id}/reviews", json={})
    assert first.status_code == 200
    review_id = first.json()["id"]
    rejected = client.post(
        f"/api/v1/projects/{project_id}/reviews/{review_id}/reject",
        json={"comment": "工时偏高，请重核"},
    )
    assert (
        rejected.status_code == 200
        and rejected.json()["status"] == "rejected"
        and rejected.json()["comment"] == "工时偏高，请重核"
    )
    row = client.get(f"/api/v1/projects/{project_id}/requirements").json()[0]
    assert (
        client.patch(
            f"/api/v1/projects/{project_id}/requirements/{row['id']}", json={"name": "重核范围"}
        ).status_code
        == 200
    )
    _pass_closure(project_id)

    second = client.post(f"/api/v1/projects/{project_id}/reviews", json={"comment": "已调整"})
    assert (
        second.status_code == 200
        and second.json()["version"] == 2
        and second.json()["status"] == "submitted"
    )

    # Re-submission after rejection creates a different immutable D snapshot.
    with Session(engine) as session:
        baselines = session.exec(
            select(Baseline).where(Baseline.project_id == project_id, Baseline.kind == "D")
        ).all()
    assert len(baselines) == 2


def test_required_answers_and_cross_tab_writes(client, monkeypatch):
    from app.models import Prototype
    from app.services import project_service
    from fastapi import HTTPException

    send = client.request

    def index_only(method, url, **kwargs):
        assert not (method.upper() != "GET" and "/prototypes" in url), "此锁版测试限于索引行"
        return send(method, url, **kwargs)

    monkeypatch.setattr(client, "request", index_only)

    project, row = _project_with_requirement(client)
    project_id = project["id"]
    url = f"/api/v1/projects/{project_id}"
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        run = AgentAssemblyRun(
            project_id=project_id,
            tenant_id=tenant.id,
            assistant_questions=["谁验收？", "是否需要英文？"],
        )
        session.add(run)
        draft = Prototype(project_id=project_id, tenant_id=tenant.id, name="只读锁版样本")
        session.add(draft)
        session.commit()
        question = f"{url}/confirmation-questions/{run.id}"
        draft_id = draft.id
    assert (
        client.post(url + "/reviews", json={}).json()["error"]["code"] == "REQUIRED_QUESTIONS_OPEN"
        and client.patch(question + "/0", json={"answer": "产品负责人"}).status_code == 200
    )
    blocked = client.post(url + "/reviews", json={})
    assert (
        blocked.status_code == 409
        and blocked.json()["error"]["code"] == "REQUIRED_QUESTIONS_OPEN"
        and client.get("/api/v1/agent/questions/summary").json()["by_project"][project_id] == 1
        and client.patch(question + "/1", json={"required": False}).status_code == 200
    )
    _pass_closure(project_id)
    assert client.post(url + "/reviews", json={}).status_code == 200
    for method, endpoint, payload in [
        ("patch", question + "/0", {"answer": "修改"}),
        ("put", url + "/rule-configs", {"rule_id": "rule"}),
        ("put", url + "/process-configs", {"process_id": "flow"}),
        ("patch", url + "/requirements/" + row["id"], {"priority": "P0"}),
        ("post", "/api/v1/agent/chat", {"project_id": project_id, "message": "增加用户管理"}),
    ]:
        response = getattr(client, method)(endpoint, json=payload)
        assert response.status_code == 409, response.text
        assert response.json()["error"]["code"] == "PROJECT_REVIEW_LOCKED"

    with Session(engine) as session:
        index = session.get(Prototype, draft_id)
        assert index is not None
        with pytest.raises(HTTPException) as locked:
            project_service.ensure_editable(session, index.project_id, index.tenant_id)
        assert cast(dict[str, Any], locked.value.detail)["code"] == "PROJECT_REVIEW_LOCKED"


def _assert_document_acceptance(client, project_url, expected, *, baseline_id=None):
    with archive_writer() as writer:
        response = client.post(
            f"{project_url}/documents/assemble", json={"baseline_id": baseline_id}
        )
        writer.assert_called_once()
    assert response.status_code == 200, response.text
    document = response.json()
    document_url = f"/api/v1/documents/{document['id']}"
    rendered = client.get(document_url).json()["rendered"]
    stored = rendered["sections"][0]["acceptance"]
    assert [(item["seq"], item["scenario"], item.get("then")) for item in stored] == expected
    assert rendered["document"]["copy_text"] == document["markdown"]
    assert "## 7 验收标准" in document["markdown"]
    word = client.post(f"{document_url}/export", json={"format": "docx"})
    assert word.status_code == 200 and word.json()["status"] == "completed", word.text
    doc = Document(str(paths.resolve_data_path(word.json()["file_path"])))
    paragraphs = [p.text for p in doc.paragraphs]
    assert "4 功能需求" in paragraphs and "7 验收标准" in paragraphs
    scope_table = next(
        table
        for table in doc.tables
        if [cell.text for cell in table.rows[0].cells]
        == ["编号", "名称", "需求描述", "业务规则", "异常与验收"]
    )
    assert scope_table.rows[1].cells[0].text == "FR-01-01"
    # 项目原始验收序号随快照保存。Markdown 和 Word 使用按文档分配的全局用例编号。
    for index, (_, scenario, outcome) in enumerate(expected, 1):
        prefix = f"AC-{index:02d}　FR-01-01"
        line = next(p for p in paragraphs if p.startswith(prefix))
        assert line in document["markdown"] and scenario in line
        assert (outcome or "通过条件待确认") in line
    sheet = client.post(f"{document_url}/export", json={"format": "xlsx"})
    assert sheet.status_code == 200 and sheet.json()["status"] == "completed", sheet.text
    workbook = load_workbook(
        str(paths.resolve_data_path(sheet.json()["file_path"])), read_only=True
    )
    try:
        assert [
            (row[1], row[2], row[5]) for row in workbook["验收准则"].values if row[0] != "需求编号"
        ] == expected
    finally:
        workbook.close()


def _assert_contract_acceptance(client, review_url, expected, approved_hash):
    response = client.get(f"{review_url}/contract")
    assert response.status_code == 200 and response.headers["x-review-hash"] == approved_hash
    paragraphs = [paragraph.text for paragraph in Document(BytesIO(response.content)).paragraphs]
    start = paragraphs.index("验收准则：") + 1
    assert (
        paragraphs[start : start + len(expected)]
        == [
            f"{seq}. {scenario}　前提：—　动作：—　预期：{outcome or '—'}"
            for seq, scenario, outcome in expected
        ]
        and paragraphs[start + len(expected)] == "版本一致性说明"
    )


@pytest.mark.parametrize(
    ("overrides", "patch", "expected"),
    [
        ([], False, [(1, "订单评审主流程", "成功")]),
        ([], True, [(1, "订单评审主流程", "成功")]),
        ([{"scenario": "项目验收", "then": "可交付"}], False, [(1, "项目验收", "可交付")]),
        (
            ["逐条核对", {"seq": 7, "scenario": "签收", "then": "已归档"}],
            True,
            [(1, "逐条核对", None), (7, "签收", "已归档")],
        ),
    ],
)
def test_acceptance_in_draft_approval_and_exports(client, overrides, patch, expected):
    project, requirement = _project_with_requirement(
        client, overrides=["待替换"] if patch else overrides
    )
    project_url = f"/api/v1/projects/{project['id']}"
    if patch:
        updated = client.patch(
            f"{project_url}/requirements/{requirement['id']}",
            json={"acceptance_overrides": overrides},
        )
        assert updated.status_code == 200, updated.text
        _pass_closure(project["id"])
    persisted = client.get(f"{project_url}/requirements").json()[0]["acceptance_overrides"]
    assert [(item["seq"], item["scenario"], item["then"]) for item in persisted] == (
        expected if overrides else []
    )
    _assert_document_acceptance(client, project_url, expected)
    submitted = client.post(f"{project_url}/reviews", json={}).json()
    review_url = f"{project_url}/reviews/{submitted['id']}"
    approved = client.post(f"{review_url}/approve", json={})
    assert approved.status_code == 200, approved.text
    snapshot = client.get(review_url).json()["approved_snapshot"]["requirements"][0]
    criteria = snapshot["acceptance_overrides"] or snapshot["atom_version"]["acceptance"]
    assert [(item["seq"], item["scenario"], item["then"]) for item in criteria] == expected
    _assert_document_acceptance(client, project_url, expected)
    _assert_contract_acceptance(client, review_url, expected, approved.json()["approved_hash"])


@pytest.mark.parametrize("use_override", [False, True], ids=["standard", "override"])
def test_legacy_approval_survives_revision_and_export(client, use_override):
    project, requirement = _project_with_requirement(client)
    project_url = f"/api/v1/projects/{project['id']}"
    submitted = client.post(f"{project_url}/reviews", json={}).json()
    review_url = f"{project_url}/reviews/{submitted['id']}"
    with Session(engine) as session:
        baseline = session.get(Baseline, submitted["baseline_id"])
        assert baseline is not None
        review = session.get(ProjectReview, submitted["id"])
        assert review is not None
        snapshot = deepcopy(baseline.snapshot)
        row = snapshot["requirements"][0]
        legacy = [{"scenario": "旧场景", "then": "旧预期"}, "旧文本"]
        if use_override:
            row["acceptance_overrides"] = legacy
        else:
            row["atom_version"]["acceptance"] = legacy
        baseline.snapshot = snapshot
        baseline.content_hash = review.baseline_hash = canonical_hash(snapshot)
        session.commit()
    approved = client.post(f"{review_url}/approve", json={})
    assert approved.status_code == 200, approved.text
    approved_hash = approved.json()["approved_hash"]
    original = client.get(review_url).json()["approved_snapshot"]
    expected = [(1, "旧场景", "旧预期"), (2, "旧文本", None)]
    _assert_document_acceptance(client, project_url, expected)
    assert client.post(f"{review_url}/revision").status_code == 200
    patched = client.patch(
        f"{project_url}/requirements/{requirement['id']}", json={"acceptance_overrides": ["R2新增"]}
    )
    assert patched.status_code == 200, patched.text
    _assert_document_acceptance(client, project_url, [(1, "R2新增", None)])
    _assert_document_acceptance(client, project_url, expected, baseline_id=submitted["baseline_id"])
    _assert_contract_acceptance(client, review_url, expected, approved_hash)
    retrieved = client.get(review_url).json()
    assert (
        retrieved["approved_snapshot"] == original
        and retrieved["approved_hash"] == canonical_hash(original) == approved_hash
        and retrieved["baseline_hash"] == canonical_hash(snapshot)
    )


@pytest.mark.parametrize(
    ("damaged", "error"),
    [
        ("baseline", "REVIEW_BASELINE_MISMATCH"),
        ("approved", "REVIEW_SNAPSHOT_MISMATCH"),
        ("empty", "REVIEW_SNAPSHOT_MISSING"),
    ],
)
def test_corrupt_approval_blocks_contract_and_list(client, damaged, error):
    project, _ = _project_with_requirement(client, code="P-REVIEW-TAMPER")
    project_id = project["id"]
    review = client.post(f"/api/v1/projects/{project_id}/reviews", json={}).json()
    approved = client.post(f"/api/v1/projects/{project_id}/reviews/{review['id']}/approve", json={})
    assert approved.status_code == 200, approved.text

    with Session(engine) as session:
        if damaged == "baseline":
            baseline = session.get(Baseline, review["baseline_id"])
            assert baseline is not None
            baseline.snapshot = {**baseline.snapshot, "tampered": True}
        else:
            approval = session.get(ProjectReview, review["id"])
            assert approval is not None
            approval.approved_snapshot = {} if damaged == "empty" else {"tampered": True}
        session.commit()

    for url in (
        f"/api/v1/projects/{project_id}/reviews/{review['id']}/contract",
        "/api/v1/projects",
    ):
        response = client.get(url)
        assert response.status_code == 409
        assert response.json()["error"]["code"] == error


def test_baseline_hash_tamper_blocks_export(client):
    project, _ = _project_with_requirement(client, code="P-REVIEW-TAMPER")
    project_id = project["id"]
    review = client.post(f"/api/v1/projects/{project_id}/reviews", json={}).json()
    approved = client.post(f"/api/v1/projects/{project_id}/reviews/{review['id']}/approve", json={})
    assert approved.status_code == 200, approved.text

    with Session(engine) as session:
        baseline = session.get(Baseline, review["baseline_id"])
        assert baseline is not None
        baseline.snapshot = {**baseline.snapshot, "tampered": True}
        session.add(baseline)
        session.commit()

    response = client.get(f"/api/v1/projects/{project_id}/reviews/{review['id']}/contract")
    assert (
        response.status_code == 409
        and response.json()["error"]["code"] == "REVIEW_BASELINE_MISMATCH"
    )


def test_contract_requires_approved_review(client):
    project, _ = _project_with_requirement(client, code="P-REVIEW-NOT-APPROVED")
    project_id = project["id"]
    review = client.post(f"/api/v1/projects/{project_id}/reviews", json={}).json()
    response = client.get(f"/api/v1/projects/{project_id}/reviews/{review['id']}/contract")
    assert response.status_code == 409 and response.json()["error"]["code"] == "REVIEW_NOT_APPROVED"


def test_review_is_hidden_outside_project_department(client):
    project, _ = _project_with_requirement(client, code="P-REVIEW-SCOPE")
    project_id = project["id"]
    review = client.post(f"/api/v1/projects/{project_id}/reviews", json={}).json()

    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        session.add(
            AppUser(
                tenant_id=tenant.id,
                email="other-reviewer@test.local",
                display_name="其他部门组长",
                hashed_password=hash_password("reviewer123"),
                role="reviewer",
                department="其他部",
            )
        )
        session.commit()
    other = _login_client("other-reviewer@test.local", "reviewer123")
    try:
        detail = other.get(f"/api/v1/projects/{project_id}/reviews/{review['id']}")
        assert detail.status_code == 404
        approved = other.post(
            f"/api/v1/projects/{project_id}/reviews/{review['id']}/approve", json={}
        )
        assert approved.status_code == 404
        exported = other.get(f"/api/v1/projects/{project_id}/reviews/{review['id']}/contract")
        assert exported.status_code == 404
    finally:
        other.close()


def test_pending_historical_review_requires_formal_approval_before_export(client):
    project, _ = _project_with_requirement(client, code="P-REVIEW-HISTORY")
    project_id = project["id"]
    submitted = client.post(f"/api/v1/projects/{project_id}/reviews", json={})
    assert submitted.status_code == 200, submitted.text
    review = submitted.json()
    with Session(engine) as session:
        from app.models import ProjectReview

        row = session.get(ProjectReview, review["id"])
        assert row is not None
        row.status = "pending_approval"
        row.submitted_by = "migration"
        row.reviewed_by = None
        row.reviewed_at = None
        row.approved_snapshot = {}
        row.approved_hash = None
        row.total_hours_after = None
        row.comment = "历史锁版：缺少可核实审批凭据，待授权人员核准"
        session.add(row)
        session.commit()

    listed = client.get(f"/api/v1/projects/{project_id}/reviews")
    assert listed.status_code == 200 and listed.json()[0]["status"] == "pending_approval"

    blocked = client.get(f"/api/v1/projects/{project_id}/reviews/{review['id']}/contract")
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "REVIEW_NOT_APPROVED"

    approved = client.post(
        f"/api/v1/projects/{project_id}/reviews/{review['id']}/approve",
        json={"comment": "补做正式审批"},
    )
    assert (
        approved.status_code == 200
        and approved.json()["status"] == "approved"
        and approved.json()["reviewed_by"] is not None
        and approved.json()["submitted_by"] != "migration"
    )

    exported = client.get(f"/api/v1/projects/{project_id}/reviews/{review['id']}/contract")
    assert exported.status_code == 200 and exported.content[:2] == b"PK"
