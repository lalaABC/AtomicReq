"""项目方案闭环审核 API 契约、权限、过期与模型失败回归测试。

测试只使用 conftest 提供的独占测试 PostgreSQL；模型调用全部在
`closure_review_service._invoke_agent` 层替换，绝不触达真实模型或真实数据库。
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from app.core.db import engine
from app.core.errors import not_found
from app.main import app
from app.models import (
    AgentAssemblyRun,
    AuditEvent,
    BusinessProcess,
    BusinessProcessVersion,
    BusinessRule,
    BusinessRuleVersion,
    Project,
    ProjectProcessConfig,
    ProjectRequirement,
    ProjectReview,
    ProjectReviewAdjustment,
    ProjectRuleConfig,
    Tenant,
)
from app.services import closure_review_model, closure_review_service
from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

ENDPOINT = "/api/v1/projects/{project_id}/closure-review"
AUDIT_OBJECT_TYPE = "project_closure_review"


def _project(client: TestClient, code: str, **extra) -> dict:
    payload = {
        "code": code,
        "name": f"{code} 项目",
        "industry": "零售电商",
        "endpoints": ["admin", "mobile"],
        "tech_stack": ["Vue 3", "Spring Boot"],
        "initial_brief": "客户希望打通门店订货、履约与售后闭环。",
    }
    payload.update(extra)
    response = client.post("/api/v1/projects", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def _greenfield(client: TestClient, project_id: str, code: str = "R-CLOSE-001", **extra) -> dict:
    payload = {
        "origin": "greenfield",
        "code": code,
        "name": "订单退款闭环",
        "custom_module_path": "订单 / 售后",
        "description": "已支付未发货订单可由客服发起全额退款，财务复核后原路退回。",
        "priority": "P0",
        "role": "客服",
        "terminal": "admin",
        "project_rules": [
            {
                "kind": "agent_assembly_confirmation",
                "fields": ["退款原因", "退款金额"],
                "constraints": ["退款金额不得超过实付金额"],
                "permissions": ["refund:create"],
            }
        ],
        "exclusions": ["已发货订单走售后换货流程"],
        "acceptance_overrides": [
            {
                "scenario": "未发货全额退款",
                "given": "订单已支付未发货",
                "when": "客服提交退款",
                "then": "财务复核后原路退回",
                "category": "main",
            },
            {
                "scenario": "超额退款拦截",
                "given": "退款金额大于实付金额",
                "when": "客服提交退款",
                "then": "系统拒绝并提示修正",
                "category": "boundary",
            },
        ],
        "estimate": {"product": 2, "design": 1, "frontend": 3, "backend": 4, "test": 2},
    }
    payload.update(extra)
    response = client.post(f"/api/v1/projects/{project_id}/requirements", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def _issue(requirement_id: str | None, severity: str = "blocker") -> dict:
    return {
        "title": "缺少财务复核节点",
        "dimension": "异常与退回",
        "severity": severity,
        "requirement_ids": [requirement_id] if requirement_id else [],
        "evidence": "需求只描述客服发起退款，未说明财务复核与驳回分支。",
        "suggestion": "在流程中补充财务复核节点、驳回回退与超时升级。",
        "suggested_answers": [
            "财务复核不通过时退回客服补充材料，并在站内信说明退回原因",
            "（增范围/另计工时）新增财务复核节点与超时自动升级规则",
        ],
    }


def _make_fake(
    *,
    verdict: str = "closed",
    issues: list[dict] | None = None,
    summary: str = "当前方案已形成完整的业务闭环。",
    model: str = "mock/closure",
    captured: dict | None = None,
    on_call=None,
):
    def fake(payload: dict) -> dict:
        if captured is not None:
            captured.clear()
            captured.update(payload)
        if on_call is not None:
            on_call()
        return {
            "ok": True,
            "model": model,
            "data": {"verdict": verdict, "summary": summary, "issues": issues or []},
        }

    return fake


def _unexpected(_payload: dict) -> dict:
    raise AssertionError("本测试不允许调用模型")


def _add_question(
    project_id: str,
    question: str,
    *,
    answer: str | None = None,
    required: bool = True,
) -> str:
    with Session(engine) as session:
        project = session.get(Project, project_id)
        assert project is not None
        decision: dict = {"required": required}
        if answer is not None:
            decision["answer"] = answer
        run = AgentAssemblyRun(
            tenant_id=project.tenant_id,
            project_id=project_id,
            actor_id="tester",
            input_text="测试追问",
            assistant_questions=[question],
            question_decisions={"0": decision},
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run.id


def _closure_audits(project_id: str) -> list[AuditEvent]:
    with Session(engine) as session:
        return list(
            session.exec(
                select(AuditEvent)
                .where(
                    AuditEvent.object_type == AUDIT_OBJECT_TYPE,
                    AuditEvent.object_id == project_id,
                )
                .order_by(col(AuditEvent.at))
            ).all()
        )


@contextmanager
def _as_user(email: str, password: str):
    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/v1/auth/login",
            json={"tenant_code": "default", "email": email, "password": password},
        )
        assert response.status_code == 200, response.text
        test_client.headers.update({"Authorization": f"Bearer {response.json()['access_token']}"})
        yield test_client


def _closure(client: TestClient, project_id: str):
    return client.get(ENDPOINT.format(project_id=project_id))


def _run_closure(client: TestClient, project_id: str, body: dict | None = None):
    return client.post(ENDPOINT.format(project_id=project_id), json=body or {})


def test_get_is_read_only_and_hash_tracks_business_content(client, monkeypatch):
    project = _project(client, "P-CLOSE-GET")
    requirement = _greenfield(client, project["id"])
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _unexpected)

    first = _closure(client, project["id"])
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["status"] == "unreviewed"
    assert body["review"] is None
    assert isinstance(body["scope_hash"], str) and len(body["scope_hash"]) == 64

    second = _closure(client, project["id"])
    assert second.json()["scope_hash"] == body["scope_hash"]

    changed = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"description": "补充财务复核与超时升级后的退款闭环。"},
    )
    assert changed.status_code == 200, changed.text
    after_requirement = _closure(client, project["id"])
    assert after_requirement.json()["scope_hash"] != body["scope_hash"]
    assert after_requirement.json()["status"] == "unreviewed"

    project_changed = client.patch(f"/api/v1/projects/{project['id']}", json={"industry": "制造业"})
    assert project_changed.status_code == 200, project_changed.text
    after_project = _closure(client, project["id"])
    assert after_project.json()["scope_hash"] != after_requirement.json()["scope_hash"]


def test_post_closed_persists_review_and_passes_server_business_scope(client, monkeypatch):
    project = _project(client, "P-CLOSE-POST")
    requirement = _greenfield(client, project["id"])
    _add_question(
        project["id"],
        "退款是否需要财务复核？",
        answer="已确认：财务复核后原路退回。",
    )
    captured: dict = {}
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake(captured=captured))

    response = _run_closure(
        client,
        project["id"],
        {
            "model": "mock/requested",
            "scope": {"requirements": [{"id": "forged", "name": "伪造范围"}]},
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "current"
    review = body["review"]
    assert review["scope_hash"] == body["scope_hash"]
    assert review["verdict"] == "closed"
    assert review["summary"] == "当前方案已形成完整的业务闭环。"
    assert review["issues"] == []
    assert review["model"] == "mock/closure"
    datetime.fromisoformat(review["reviewed_at"])

    scope = captured["scope"]
    assert captured["model"] == "mock/requested"
    assert all(item["id"] != "forged" for item in scope["requirements"])
    assert scope["project"]["id"] == project["id"]
    assert scope["project"]["industry"] == "零售电商"
    assert scope["project"]["endpoints"] == ["admin", "mobile"]
    assert scope["project"]["tech_stack"] == ["Vue 3", "Spring Boot"]
    assert "门店订货" in scope["project"]["initial_brief"]

    row = next(item for item in scope["requirements"] if item["id"] == requirement["id"])
    assert row["name"] == "订单退款闭环"
    assert row["module"] == "订单 / 售后"
    assert "财务复核" in row["description"]
    assert "客服" in row["roles"]
    assert "admin" in row["terminals"]
    assert row["business_rules"]
    assert row["exclusions"] == ["已发货订单走售后换货流程"]
    assert len(row["acceptance"]) == 2
    assert scope["confirmation_questions"][0]["status"] == "confirmed"
    assert scope["confirmation_questions"][0]["answer"] == "已确认：财务复核后原路退回。"

    monkeypatch.setattr(closure_review_service, "_invoke_agent", _unexpected)
    again = _closure(client, project["id"])
    assert again.status_code == 200
    assert again.json()["status"] == "current"
    # 2.0 起留痕附带轮次与豁免计数；两次读取内容一致。
    assert again.json()["review"] == {**review, "round": 1, "waived_count": 0}

    audits = _closure_audits(project["id"])
    assert len(audits) == 1
    # 审计 after 由服务端写入，契约上必非空。
    assert cast(dict[str, Any], audits[0].after)["scope_hash"] == review["scope_hash"]
    assert cast(dict[str, Any], audits[0].after)["verdict"] == "closed"

    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    saved = next(item for item in detail["requirements"] if item["id"] == requirement["id"])
    assert saved["description"] == requirement["description"]
    assert saved["estimate"] == requirement["estimate"]
    with Session(engine) as session:
        assert (
            session.exec(
                select(ProjectReview).where(ProjectReview.project_id == project["id"])
            ).first()
            is None
        )


def test_open_question_closed_corrected_to_gaps_then_retry_after_answer(client, monkeypatch):
    project = _project(client, "P-CLOSE-QUESTION")
    _greenfield(client, project["id"])
    run_id = _add_question(project["id"], "退款是否需要财务复核？")
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake())

    corrected = _run_closure(client, project["id"])
    assert corrected.status_code == 200, corrected.text
    body = corrected.json()
    assert body["status"] == "current"
    assert body["review"]["verdict"] == "gaps"
    assert "必答问题尚未确认" in [issue["title"] for issue in body["review"]["issues"]]
    assert len(_closure_audits(project["id"])) == 1

    answered = client.patch(
        f"/api/v1/projects/{project['id']}/confirmation-questions/{run_id}/0",
        json={"answer": "已确认：财务复核后原路退回。"},
    )
    assert answered.status_code == 200, answered.text

    retried = _run_closure(client, project["id"])
    assert retried.status_code == 200, retried.text
    assert retried.json()["status"] == "current"
    assert retried.json()["review"]["verdict"] == "closed"


@pytest.mark.parametrize(
    ("verdict", "severity"),
    [("gaps", "blocker"), ("insufficient", "clarify")],
)
def test_non_closed_verdicts_are_persisted(client, monkeypatch, verdict, severity):
    project = _project(client, f"P-CLOSE-{verdict.upper()}")
    requirement = _greenfield(client, project["id"])
    issue = _issue(requirement["id"], severity)
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(
            verdict=verdict,
            issues=[issue],
            summary="方案仍有未闭环的业务缺口。",
        ),
    )

    response = _run_closure(client, project["id"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "current"
    assert body["review"]["verdict"] == verdict
    saved = body["review"]["issues"][0]
    assert saved["title"] == issue["title"]
    assert saved["severity"] == severity
    assert saved["requirement_ids"] == [requirement["id"]]
    # 2.0 起每条问题都带稳定指纹，供豁免与跨轮对齐。
    assert isinstance(saved["fingerprint"], str) and len(saved["fingerprint"]) == 12


def test_invalid_model_outputs_never_pass(client, monkeypatch):
    """2.0 契约：结构性失败（契约缺失/失控）仍拒绝；小格式瑕疵逐条自愈不 502。"""
    project = _project(client, "P-CLOSE-INVALID")
    requirement = _greenfield(client, project["id"])
    blocker = _issue(requirement["id"], "blocker")
    unknown = _issue("pre_unknown_requirement", "blocker")

    non_string_summary = {
        "ok": True,
        "model": "mock/closure",
        "data": {"verdict": "closed", "summary": 123, "issues": []},
    }
    non_string_model = {
        "ok": True,
        "model": 123,
        "data": {"verdict": "closed", "summary": "已闭环", "issues": []},
    }

    # 一、结构性失败仍然 502：绝不放水。
    structural_cases = [
        ({"ok": True, "model": "mock/closure", "data": {}}, "CLOSURE_REVIEW_OUTPUT_INVALID"),
        (
            {
                "ok": True,
                "model": "mock/closure",
                "data": {"verdict": "maybe", "summary": "说不清", "issues": []},
            },
            "CLOSURE_REVIEW_OUTPUT_INVALID",
        ),
        (
            {
                "ok": True,
                "model": "mock/closure",
                "data": {"verdict": "gaps", "summary": "", "issues": [blocker]},
            },
            "CLOSURE_REVIEW_MODEL_FAILED",
        ),
        (
            {
                "ok": True,
                "model": "mock/closure",
                "data": {"verdict": "gaps", "summary": "有缺口", "issues": "不是数组"},
            },
            "CLOSURE_REVIEW_MODEL_FAILED",
        ),
        (non_string_summary, "CLOSURE_REVIEW_OUTPUT_INVALID"),
        (non_string_model, "CLOSURE_REVIEW_OUTPUT_INVALID"),
        (
            {"ok": False, "model": "mock/closure", "error": "模型输出被上限截断"},
            "CLOSURE_REVIEW_MODEL_FAILED",
        ),
    ]
    for case, expected_code in structural_cases:
        monkeypatch.setattr(
            closure_review_service, "_invoke_agent", lambda _payload, value=case: value
        )
        response = _run_closure(client, project["id"])
        assert response.status_code == 502, (case, response.text)
        assert response.json()["error"]["code"] == expected_code, (case, response.text)
        assert _closure(client, project["id"]).json()["status"] == "unreviewed"
        assert _closure_audits(project["id"]) == []

    # 一之二、违反硬规则同样拒绝并说明原因：维度不在六个维度里、补齐答案不足、
    # 出现技术黑话、判信息不足却零问题、初审超过 6 条。
    rule_cases: list[tuple[str, dict, str]] = [
        (
            "gaps",
            {**_issue(requirement["id"]), "dimension": "业务流程"},
            "不在六个维度里",
        ),
        ("gaps", {**_issue(requirement["id"]), "suggested_answers": []}, "补齐答案要 2~3 条"),
        (
            "gaps",
            {**_issue(requirement["id"]), "suggestion": "建议对接第三方 API 统一处理"},
            "技术黑话",
        ),
        ("insufficient", {}, "信息不足时至少要报 1 条问题"),
        (
            "gaps",
            {"__many__": True},
            "初审最多报 6 条问题",
        ),
    ]
    for verdict, issue, expected in rule_cases:
        issues = (
            [{**_issue(requirement["id"]), "title": f"缺口 {index}"} for index in range(7)]
            if issue.get("__many__")
            else [issue]
            if issue
            else []
        )
        monkeypatch.setattr(
            closure_review_service,
            "_invoke_agent",
            _make_fake(verdict=verdict, issues=issues, summary="方案仍有缺口。"),
        )
        response = _run_closure(client, project["id"])
        assert response.status_code == 502, (expected, response.text)
        assert expected in response.json()["error"]["message"], response.text
        assert _closure(client, project["id"]).json()["status"] == "unreviewed"
        assert _closure_audits(project["id"]) == []

    # 二、可自愈的小瑕疵：引用了不存在的需求 id——该引用剔除，问题降级为项目级。
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(verdict="gaps", issues=[unknown], summary="发现缺口。"),
    )
    healed = _run_closure(client, project["id"])
    assert healed.status_code == 200, healed.text
    body = healed.json()
    assert body["status"] == "current"
    assert body["review"]["verdict"] == "gaps"
    assert body["review"]["issues"][0]["requirement_ids"] == []

    # 三、severity 同义词映射：critical 按 blocker 处理，模型谎报 closed 被校正为 gaps。
    critical = dict(blocker)
    critical["severity"] = "critical"
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(verdict="closed", issues=[critical], summary="已闭环"),
    )
    corrected = _run_closure(client, project["id"])
    assert corrected.status_code == 200, corrected.text
    review = corrected.json()["review"]
    assert review["verdict"] == "gaps"
    assert review["issues"][0]["severity"] == "blocker"
    # 留痕只写一次本次运行；前一次自愈运行的留痕已在上面产生。
    assert len(_closure_audits(project["id"])) == 2


def test_model_subprocess_failure_hides_stderr_and_can_retry(client, monkeypatch):
    project = _project(client, "P-CLOSE-PROCESS")
    _greenfield(client, project["id"])
    monkeypatch.setattr(closure_review_model.shutil, "which", lambda _name: "/usr/bin/env")

    def failing_run(*_args, **_kwargs):
        return SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="SECRET_TOKEN=sk-live-should-not-leak\nTraceback (most recent call last):",
        )

    monkeypatch.setattr(closure_review_model.subprocess, "run", failing_run)
    failed = _run_closure(client, project["id"])
    assert failed.status_code == 502
    assert failed.json()["error"]["code"] == "CLOSURE_REVIEW_MODEL_FAILED"
    lowered = failed.text.lower()
    assert "secret_token" not in lowered
    assert "sk-live" not in lowered
    assert "traceback" not in lowered
    assert _closure_audits(project["id"]) == []

    def timeout_run(*_args, **_kwargs):
        raise closure_review_model.subprocess.TimeoutExpired("node", 120)

    monkeypatch.setattr(closure_review_model.subprocess, "run", timeout_run)
    timed_out = _run_closure(client, project["id"])
    assert timed_out.status_code == 502
    assert "超时" in timed_out.json()["error"]["message"]

    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake())
    retried = _run_closure(client, project["id"])
    assert retried.status_code == 200, retried.text
    assert retried.json()["status"] == "current"


def test_stale_after_content_change_and_old_hash_retained(client, monkeypatch):
    project = _project(client, "P-CLOSE-STALE")
    original_description = "已支付未发货订单可由客服发起全额退款，财务复核后原路退回。"
    requirement = _greenfield(client, project["id"])
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake())
    created = _run_closure(client, project["id"]).json()
    old_hash = created["scope_hash"]
    assert created["status"] == "current"

    # 工时变化不参与业务闭环判断，不应让报告过期。
    client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"estimate": {"product": 3, "design": 2, "frontend": 4, "backend": 5, "test": 3}},
    )
    assert _closure(client, project["id"]).json()["status"] == "current"

    changed = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"description": "新增财务复核驳回后回退客服补录的异常分支。"},
    )
    assert changed.status_code == 200, changed.text
    stale = _closure(client, project["id"]).json()
    assert stale["status"] == "stale"
    assert stale["scope_hash"] != old_hash
    assert stale["review"]["scope_hash"] == old_hash
    assert stale["review"]["verdict"] == "closed"
    assert len(_closure_audits(project["id"])) == 1

    restored = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"description": original_description},
    )
    assert restored.status_code == 200, restored.text
    current_again = _closure(client, project["id"]).json()
    assert current_again["status"] == "current"
    assert current_again["scope_hash"] == old_hash
    assert current_again["review"]["scope_hash"] == old_hash


def test_change_during_model_call_marks_stale_without_project_lock(client, monkeypatch):
    project = _project(client, "P-CLOSE-RACE")
    requirement = _greenfield(client, project["id"])

    def mutate_while_model_runs() -> None:
        # 若 POST 在等模型时持有项目锁/长事务，这里会因 NOWAIT 直接失败。
        with Session(engine) as session:
            session.exec(
                select(Project).where(Project.id == project["id"]).with_for_update(nowait=True)
            ).one()
            row = session.get(ProjectRequirement, requirement["id"])
            assert row is not None
            row.name = "审核期间被人工修改的名称"
            row.updated_at = datetime.now(UTC)
            session.add(row)
            session.commit()

    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(on_call=mutate_while_model_runs),
    )
    response = _run_closure(client, project["id"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "stale"
    assert body["review"]["scope_hash"] != body["scope_hash"]
    assert body["review"]["verdict"] == "closed"

    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    saved = next(item for item in detail["requirements"] if item["id"] == requirement["id"])
    assert saved["name"] == "审核期间被人工修改的名称"
    assert _closure(client, project["id"]).json()["status"] == "stale"


def test_empty_project_is_friendly_and_can_retry_after_adding_requirement(client, monkeypatch):
    project = _project(client, "P-CLOSE-EMPTY")
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _unexpected)

    rejected = _run_closure(client, project["id"])
    assert rejected.status_code == 400
    error = rejected.json()["error"]
    assert error["code"] == "CLOSURE_REVIEW_EMPTY_PROJECT"
    assert "已纳入需求" in error["message"]
    empty = _closure(client, project["id"]).json()
    assert empty["status"] == "unreviewed"
    assert empty["review"] is None

    _greenfield(client, project["id"])
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake())
    retried = _run_closure(client, project["id"])
    assert retried.status_code == 200, retried.text
    assert retried.json()["status"] == "current"


def test_cross_project_isolation_and_audit_access_control(client, monkeypatch):
    client.post("/api/v1/rbac/departments", json={"name": "销售部"})
    created = client.post(
        "/api/v1/auth/users",
        json={
            "email": "closure-bd@test.local",
            "display_name": "Closure BD",
            "password": "bd123456",
            "role": "bd",
            "department": "销售部",
        },
    )
    assert created.status_code == 200, created.text
    bd_id = created.json()["id"]
    project_a = _project(client, "P-CLOSE-A", owner_id=bd_id)
    project_b = _project(client, "P-CLOSE-B")
    requirement_a = _greenfield(client, project_a["id"], code="R-A-001")
    requirement_b = _greenfield(client, project_b["id"], code="R-B-001")
    assert requirement_a["name"] == requirement_b["name"]

    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake())
    reviewed = _run_closure(client, project_a["id"])
    assert reviewed.status_code == 200, reviewed.text
    review_a = reviewed.json()["review"]
    assert reviewed.json()["status"] == "current"

    # 相同业务内容的另一个项目不能复用 A 的结果。
    project_b_state = _closure(client, project_b["id"]).json()
    assert project_b_state["status"] == "unreviewed"
    assert project_b_state["review"] is None
    assert project_b_state["scope_hash"] != review_a["scope_hash"]

    # 宽查询不得披露闭环审核留痕，即使调用者是管理员。
    admin_broad = client.get("/api/v1/audit-events").json()
    assert all(row["object_type"] != AUDIT_OBJECT_TYPE for row in admin_broad)
    admin_project_a = client.get(
        "/api/v1/audit-events",
        params={"object_type": AUDIT_OBJECT_TYPE, "object_id": project_a["id"]},
    )
    assert admin_project_a.status_code == 200, admin_project_a.text
    assert len(admin_project_a.json()) == 1

    monkeypatch.setattr(closure_review_service, "_invoke_agent", _unexpected)
    with _as_user("closure-bd@test.local", "bd123456") as bd_client:
        allowed = bd_client.get(ENDPOINT.format(project_id=project_a["id"]))
        assert allowed.status_code == 200, allowed.text
        assert allowed.json()["status"] == "current"

        denied = bd_client.get(ENDPOINT.format(project_id=project_b["id"]))
        assert denied.status_code == 404, denied.text
        denied_post = bd_client.post(ENDPOINT.format(project_id=project_b["id"]), json={})
        assert denied_post.status_code == 404, denied_post.text

        missing_id = bd_client.get(
            "/api/v1/audit-events", params={"object_type": AUDIT_OBJECT_TYPE}
        )
        assert missing_id.status_code == 400, missing_id.text
        assert missing_id.json()["error"]["code"] == "PROJECT_ID_REQUIRED"

        cross = bd_client.get(
            "/api/v1/audit-events",
            params={"object_type": AUDIT_OBJECT_TYPE, "object_id": project_b["id"]},
        )
        assert cross.status_code == 404, cross.text

        own = bd_client.get(
            "/api/v1/audit-events",
            params={"object_type": AUDIT_OBJECT_TYPE, "object_id": project_a["id"]},
        )
        assert own.status_code == 200, own.text
        assert [row["object_id"] for row in own.json()] == [project_a["id"]]

        # 租户宽查询需要 audit.view：bd 角色没有该权限，闭环审核的逐项目校验不受影响。
        broad = bd_client.get("/api/v1/audit-events")
        assert broad.status_code == 403, broad.text


def test_project_audit_events_follow_project_access(client):
    """单项目留痕按项目权限放行；宽查询仍然要求 audit.view。"""
    email = "audit-owner@example.com"
    password = "auditpass123"
    client.post("/api/v1/rbac/departments", json={"name": "销售部"})
    created = client.post(
        "/api/v1/auth/users",
        json={
            "email": email,
            "display_name": "留痕项目负责人",
            "password": password,
            "role": "bd",
            "department": "销售部",
        },
    )
    assert created.status_code == 200, created.text
    owner_id = created.json()["id"]
    own = _project(client, "P-AUDIT-OWN", owner_id=owner_id)
    other = _project(client, "P-AUDIT-OTHER")

    # 管理员有全部项目权限，单项目查询不受 audit.view 影响。
    admin = client.get(
        "/api/v1/audit-events",
        params={"object_type": "project", "object_id": own["id"]},
    )
    assert admin.status_code == 200, admin.text
    assert any(row["object_id"] == own["id"] for row in admin.json())

    with _as_user(email, password) as bd_client:
        own_events = bd_client.get(
            "/api/v1/audit-events",
            params={"object_type": "project", "object_id": own["id"]},
        )
        assert own_events.status_code == 200, own_events.text
        assert any(row["object_id"] == own["id"] for row in own_events.json())

        cross = bd_client.get(
            "/api/v1/audit-events",
            params={"object_type": "project", "object_id": other["id"]},
        )
        assert cross.status_code == 404, cross.text

        # 不带项目限定的宽查询仍然要 audit.view。
        assert (
            bd_client.get("/api/v1/audit-events", params={"object_type": "project"}).status_code
            == 403
        )
        assert bd_client.get("/api/v1/audit-events").status_code == 403


def test_locked_project_is_read_only_for_closure_review(client, monkeypatch):
    project = _project(client, "P-CLOSE-LOCK")
    requirement = _greenfield(client, project["id"])
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake())
    assert _run_closure(client, project["id"]).status_code == 200

    submitted = client.post(f"/api/v1/projects/{project['id']}/reviews", json={})
    assert submitted.status_code == 200, submitted.text
    review_id = submitted.json()["id"]

    closure = _run_closure(client, project["id"])
    assert closure.status_code == 200, closure.text
    assert closure.json()["status"] == "current"

    blocked = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"name": "锁定后不应被修改"},
    )
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["error"]["code"] == "PROJECT_REVIEW_LOCKED"

    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    assert detail["revision_locked"] is True
    saved = next(item for item in detail["requirements"] if item["id"] == requirement["id"])
    assert saved["name"] == requirement["name"]

    with Session(engine) as session:
        review = session.get(ProjectReview, review_id)
        assert review is not None
        assert review.status == "submitted"
        assert (
            session.exec(
                select(ProjectReviewAdjustment).where(
                    ProjectReviewAdjustment.review_id == review_id
                )
            ).first()
            is None
        )


def test_scope_contains_project_rules_processes_and_question_state(client, monkeypatch):
    rule = client.post(
        "/api/v1/rules",
        json={
            "code": "RL-CLOSE-001",
            "name": "退款金额校验",
            "rule_type": "validation",
            "statement": "退款金额不得超过订单实付金额。",
            "parameter_schema": {"type": "object", "properties": {"ratio": {"type": "number"}}},
            "default_params": {"ratio": 1.0},
            "severity": "blocking",
        },
    )
    assert rule.status_code == 200, rule.text
    rule_row = rule.json()
    process = client.post(
        "/api/v1/processes",
        json={
            "code": "FL-CLOSE-001",
            "name": "退款财务复核流程",
            "description": "客服发起，财务复核后原路退回。",
            "sla_policy": "48 小时未处理升级到财务主管",
            "steps": [
                {
                    "seq": 1,
                    "step_key": "submit",
                    "step_type": "requirement",
                    "role": "客服",
                    "terminal": "admin",
                },
                {
                    "seq": 2,
                    "step_key": "approve",
                    "step_type": "approval",
                    "role": "财务",
                    "terminal": "admin",
                    "next_step_key": "done",
                },
                {
                    "seq": 3,
                    "step_key": "done",
                    "step_type": "notification",
                    "role": "系统",
                    "terminal": "admin",
                },
            ],
        },
    )
    assert process.status_code == 200, process.text
    process_row = process.json()

    project = _project(client, "P-CLOSE-SCOPE")
    _greenfield(
        client,
        project["id"],
        process_refs=[
            {
                "process_id": process_row["id"],
                "code": process_row["code"],
                "name": process_row["name"],
            }
        ],
    )
    rule_config = client.put(
        f"/api/v1/projects/{project['id']}/rule-configs",
        json={"rule_id": rule_row["id"], "params": {"ratio": 0.9}},
    )
    assert rule_config.status_code == 200, rule_config.text
    process_config = client.put(
        f"/api/v1/projects/{project['id']}/process-configs",
        json={"process_id": process_row["id"], "params": {"auto_escalate": True}},
    )
    assert process_config.status_code == 200, process_config.text
    _add_question(project["id"], "退款是否需要财务复核？", answer="已确认：需要财务复核。")

    captured: dict = {}
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake(captured=captured))
    response = _run_closure(client, project["id"])
    assert response.status_code == 200, response.text
    scope = captured["scope"]
    assert scope["business_rules"][0]["code"] == "RL-CLOSE-001"
    assert scope["business_rules"][0]["statement"] == "退款金额不得超过订单实付金额。"
    assert scope["business_rules"][0]["params"] == {"ratio": 0.9}
    process_scope = scope["business_processes"][0]
    assert process_scope["code"] == "FL-CLOSE-001"
    assert process_scope["sla_policy"] == "48 小时未处理升级到财务主管"
    assert [step["role"] for step in process_scope["steps"]] == ["客服", "财务", "系统"]
    assert scope["requirements"][0]["process_refs"][0]["process_id"] == process_row["id"]
    assert scope["confirmation_questions"][0]["status"] == "confirmed"

    client.put(
        f"/api/v1/projects/{project['id']}/rule-configs",
        json={"rule_id": rule_row["id"], "params": {"ratio": 0.8}},
    )
    assert _closure(client, project["id"]).json()["status"] == "stale"


def test_hash_covers_long_text_and_all_acceptance_items(client):
    project = _project(client, "P-CLOSE-LONG")
    requirement = _greenfield(client, project["id"])
    long_description = "甲" * 9000
    updated = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"description": long_description},
    )
    assert updated.status_code == 200, updated.text
    first_hash = _closure(client, project["id"]).json()["scope_hash"]

    tail_changed = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"description": long_description + "尾部事实变更"},
    )
    assert tail_changed.status_code == 200, tail_changed.text
    second_hash = _closure(client, project["id"]).json()["scope_hash"]
    assert second_hash != first_hash

    acceptances = [
        {"scenario": f"验收场景 {index}", "then": "通过", "category": "main"}
        for index in range(101)
    ]
    accepted = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"acceptance_overrides": acceptances},
    )
    assert accepted.status_code == 200, accepted.text
    third_hash = _closure(client, project["id"]).json()["scope_hash"]
    assert third_hash != second_hash

    changed = [dict(item) for item in acceptances]
    changed[-1]["then"] = "第 101 条验收标准变更"
    changed_resp = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"acceptance_overrides": changed},
    )
    assert changed_resp.status_code == 200, changed_resp.text
    fourth_hash = _closure(client, project["id"]).json()["scope_hash"]
    assert fourth_hash != third_hash


def test_hash_covers_requirement_after_first_100(client):
    project = _project(client, "P-CLOSE-MANY")
    _greenfield(client, project["id"])
    with Session(engine) as session:
        row = session.get(Project, project["id"])
        assert row is not None
        for index in range(1, 101):
            session.add(
                ProjectRequirement(
                    tenant_id=row.tenant_id,
                    project_id=row.id,
                    code=f"BULK-{index:03d}",
                    name=f"批量需求 {index}",
                    origin="greenfield",
                    description=f"批量需求 {index} 的完整描述",
                    status="included",
                    priority="P1",
                )
            )
        session.commit()

    first_hash = _closure(client, project["id"]).json()["scope_hash"]
    with Session(engine) as session:
        last = session.exec(
            select(ProjectRequirement).where(
                ProjectRequirement.project_id == project["id"],
                ProjectRequirement.code == "BULK-100",
            )
        ).one()
        last.description = "第 101 条需求的尾部事实变更"
        session.add(last)
        session.commit()
    second_hash = _closure(client, project["id"]).json()["scope_hash"]
    assert second_hash != first_hash


def test_post_rejects_scope_that_node_would_truncate(client, monkeypatch):
    project = _project(client, "P-CLOSE-TOO-LARGE")
    requirement = _greenfield(client, project["id"])
    updated = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"description": "甲" * 9000},
    )
    assert updated.status_code == 200, updated.text
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _unexpected)

    rejected = _run_closure(client, project["id"])
    assert rejected.status_code == 400, rejected.text
    assert rejected.json()["error"]["code"] == "CLOSURE_REVIEW_SCOPE_TOO_LARGE"
    assert "超过单次上限" in rejected.json()["error"]["message"]
    assert _closure(client, project["id"]).json()["status"] == "unreviewed"
    assert _closure_audits(project["id"]) == []

    too_many = {
        "requirements": [{"id": f"req-{index}", "name": f"需求 {index}"} for index in range(201)]
    }
    assert closure_review_model.model_scope_violation(too_many) is not None
    too_long = {
        "requirements": [
            {"id": f"req-{index}", "name": f"需求 {index}", "description": "甲" * 3000}
            for index in range(21)
        ]
    }
    assert closure_review_model.model_scope_violation(too_long) is not None


def test_get_prefers_matching_current_hash_over_newer_stale_event(client, monkeypatch):
    project = _project(client, "P-CLOSE-OUT-OF-ORDER")
    requirement = _greenfield(client, project["id"])

    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(summary="第一版方案已闭环。"),
    )
    first = _run_closure(client, project["id"]).json()
    first_hash = first["scope_hash"]
    assert first["review"]["summary"] == "第一版方案已闭环。"

    changed = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"description": "第二版补充财务复核驳回分支。"},
    )
    assert changed.status_code == 200, changed.text
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(summary="第二版方案已闭环。"),
    )
    second = _run_closure(client, project["id"]).json()
    second_hash = second["scope_hash"]
    assert second_hash != first_hash
    assert second["review"]["summary"] == "第二版方案已闭环。"

    # 模拟第一版快照的慢请求在第二版已通过之后才完成并写入留痕。
    with Session(engine) as session:
        row = session.get(Project, project["id"])
        assert row is not None
        session.add(
            AuditEvent(
                tenant_id=row.tenant_id,
                actor_id="tester",
                role="admin",
                at=datetime.now(UTC),
                object_type=AUDIT_OBJECT_TYPE,
                object_id=project["id"],
                action="reviewed",
                after={
                    "scope_hash": first_hash,
                    "verdict": "gaps",
                    "summary": "慢请求返回的第一版旧结论。",
                    "issues": [],
                    "model": "mock/old",
                    "reviewed_at": datetime.now(UTC).isoformat(),
                },
            )
        )
        session.commit()

    state = _closure(client, project["id"]).json()
    assert state["status"] == "current"
    assert state["scope_hash"] == second_hash
    assert state["review"]["scope_hash"] == second_hash
    assert state["review"]["summary"] == "第二版方案已闭环。"


def test_cross_tenant_rule_and_process_links_are_not_exposed(client, monkeypatch):
    project = _project(client, "P-CLOSE-TENANT-JOIN")
    _greenfield(client, project["id"])
    with Session(engine) as session:
        project_row = session.get(Project, project["id"])
        assert project_row is not None
        other = Tenant(code="closure-other", name="其他租户")
        session.add(other)
        session.flush()
        rule = BusinessRule(
            tenant_id=other.id,
            code="RL-OTHER-001",
            name="其他租户规则",
            rule_type="validation",
            status="active",
        )
        session.add(rule)
        session.flush()
        rule_version = BusinessRuleVersion(
            tenant_id=other.id,
            rule_id=rule.id,
            semver="1.0.0",
            status="published",
            statement="其他租户规则不得进入本项目审核范围。",
            content_hash="other-rule-hash",
        )
        session.add(rule_version)
        session.flush()
        process = BusinessProcess(
            tenant_id=other.id,
            code="FL-OTHER-001",
            name="其他租户流程",
            status="active",
        )
        session.add(process)
        session.flush()
        process_version = BusinessProcessVersion(
            tenant_id=other.id,
            process_id=process.id,
            semver="1.0.0",
            status="published",
            description="其他租户流程不得进入本项目审核范围。",
            content_hash="other-process-hash",
        )
        session.add(process_version)
        session.flush()
        session.add(
            ProjectRuleConfig(
                tenant_id=project_row.tenant_id,
                project_id=project["id"],
                rule_id=rule.id,
                rule_version_id=rule_version.id,
                params={"cross_tenant": True},
            )
        )
        session.add(
            ProjectProcessConfig(
                tenant_id=project_row.tenant_id,
                project_id=project["id"],
                process_id=process.id,
                process_version_id=process_version.id,
                params={"cross_tenant": True},
            )
        )
        session.commit()

    captured: dict = {}
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake(captured=captured))
    response = _run_closure(client, project["id"])
    assert response.status_code == 200, response.text
    assert captured["scope"]["business_rules"] == []
    assert captured["scope"]["business_processes"] == []


def test_access_recheck_after_model_prevents_audit(client, monkeypatch):
    project = _project(client, "P-CLOSE-ACCESS-REVOKE")
    _greenfield(client, project["id"])
    revoked = {"value": False}
    original = closure_review_service.project_service.require_project_access

    def guarded(session, project_id, actor):
        if revoked["value"]:
            raise not_found("project", project_id)
        return original(session, project_id, actor)

    monkeypatch.setattr(closure_review_service.project_service, "require_project_access", guarded)

    def revoke_then_pass(_payload):
        revoked["value"] = True
        return {
            "ok": True,
            "model": "mock/closure",
            "data": {"verdict": "closed", "summary": "已闭环", "issues": []},
        }

    monkeypatch.setattr(closure_review_service, "_invoke_agent", revoke_then_pass)
    response = _run_closure(client, project["id"])
    assert response.status_code == 404, response.text
    assert _closure_audits(project["id"]) == []


def _published_reuse_atom(client: TestClient) -> dict:
    created = client.post(
        "/api/v1/atoms",
        json={
            "code": "REQ-CLOSE-ROLE",
            "name": "买家退款申请",
            "statement": "买家可在订单未发货前申请退款。",
            "module_path": "订单 / 售后",
            "scope": {"roles": ["买家"], "terminals": ["mobile"]},
            "rules": ["仅未发货订单可申请"],
            "estimate": {"product": 1, "design": 1, "frontend": 2, "backend": 3, "test": 1},
            "acceptance": [
                {
                    "scenario": "买家申请退款",
                    "then": "进入退款流程",
                    "category": "main",
                }
            ],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["current_version"]["id"]
    published = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 200, published.text
    return created.json()


def test_effective_roles_and_terminals_prefer_project_values(client, monkeypatch):
    atom = _published_reuse_atom(client)
    project = _project(client, "P-CLOSE-ROLE-PRECEDENCE")
    version_id = atom["current_version"]["id"]
    override = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "R-ROLE-OVERRIDE",
            "atom_version_id": version_id,
            "role": "客服",
            "terminal": "admin",
        },
    )
    assert override.status_code == 200, override.text
    inherited = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={"code": "R-ROLE-INHERIT", "atom_version_id": version_id},
    )
    assert inherited.status_code == 200, inherited.text

    captured: dict = {}
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake(captured=captured))
    response = _run_closure(client, project["id"])
    assert response.status_code == 200, response.text
    rows = {row["code"]: row for row in captured["scope"]["requirements"]}

    override_row = rows["R-ROLE-OVERRIDE"]
    assert override_row["roles"] == ["客服"]
    assert override_row["roles_source"] == "project"
    assert override_row["standard_roles"] == ["买家"]
    assert override_row["terminals"] == ["admin"]
    assert override_row["terminals_source"] == "project"
    assert override_row["standard_terminals"] == ["mobile"]

    inherited_row = rows["R-ROLE-INHERIT"]
    assert inherited_row["roles"] == ["买家"]
    assert inherited_row["roles_source"] == "standard"
    assert inherited_row["terminals"] == ["mobile"]
    assert inherited_row["terminals_source"] == "standard"


def test_requirement_rule_reference_body_is_resolved_and_changes_stale(client, monkeypatch):
    rule = client.post(
        "/api/v1/rules",
        json={
            "code": "RL-CLOSE-EVIDENCE",
            "name": "退款金额校验",
            "rule_type": "validation",
            "statement": "退款金额不得超过订单实付金额。",
            "severity": "blocking",
        },
    )
    assert rule.status_code == 200, rule.text
    rule_row = rule.json()
    first_version_id = rule_row["current_version_id"]
    project = _project(client, "P-CLOSE-RULE-EVIDENCE")
    requirement = _greenfield(
        client,
        project["id"],
        project_rules=[
            {"code": rule_row["code"]},
        ],
    )

    captured: dict = {}
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake(captured=captured))
    response = _run_closure(client, project["id"])
    assert response.status_code == 200, response.text
    row = captured["scope"]["requirements"][0]
    statements = [item.get("statement") for item in row["business_rules"] if isinstance(item, dict)]
    assert "退款金额不得超过订单实付金额。" in statements
    assert row["project_rule_refs"][0]["code"] == rule_row["code"]

    body_changed = client.patch(
        f"/api/v1/rules/{rule_row['id']}",
        json={"statement": "退款金额不得超过订单实付金额的 90%。"},
    )
    assert body_changed.status_code == 200, body_changed.text
    assert _closure(client, project["id"]).json()["status"] == "stale"

    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake())
    refreshed = _run_closure(client, project["id"])
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["status"] == "current"

    ref_changed = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={
            "project_rules": [
                {
                    "rule_id": rule_row["id"],
                    "code": rule_row["code"],
                    "rule_version_id": first_version_id,
                }
            ]
        },
    )
    assert ref_changed.status_code == 200, ref_changed.text
    assert _closure(client, project["id"]).json()["status"] == "stale"


def test_deterministic_lint_merges_dedupes_and_forces_gaps(client, monkeypatch):
    project = _project(client, "P-CLOSE-LINT")
    requirement = _greenfield(
        client,
        project["id"],
        layer="frontend",
        page_name=None,
        backend_dependencies=["退款审批"],
    )
    captured: dict = {}
    # 模型重复罗列同一机械硬伤，并给出自己的跨需求问题；合并后仍必须去重。
    duplicate = {
        "title": "未说明所属页面",
        "dimension": "正常处理与交接",
        "severity": "clarify",
        "requirement_ids": [requirement["id"]],
        "evidence": "需求没有说明属于哪个页面。",
        "suggestion": "补充所属页面。",
        "suggested_answers": [
            "把该功能归入「退款审批」页面",
            "（增范围/另计工时）新增一个退款审批页面",
        ],
    }
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(
            verdict="gaps",
            issues=[duplicate, _issue(requirement["id"])],
            captured=captured,
        ),
    )

    response = _run_closure(client, project["id"])
    assert response.status_code == 200, response.text
    body = response.json()
    review = body["review"]
    assert body["status"] == "current"
    assert review["verdict"] == "gaps"
    titles = [issue["title"] for issue in review["issues"]]
    assert titles.count("未说明所属页面") == 1
    assert "依赖的功能不在当前方案中" in titles
    assert len(review["issues"]) <= closure_review_model.MAX_ISSUES
    # 已知机械硬伤以精简摘要传给模型，提示它不要重复罗列。
    known = captured["known_issues"]
    assert set(known[0]) == {"title", "dimension", "severity", "requirement_ids"}
    assert "未说明所属页面" in [issue["title"] for issue in known]

    # 模型返回 closed 但确定性硬伤仍在时，最终结论必须被强校正为 gaps。
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(verdict="closed", issues=[]),
    )
    forced = _run_closure(client, project["id"])
    assert forced.status_code == 200, forced.text
    forced_review = forced.json()["review"]
    assert forced_review["verdict"] == "gaps"
    assert [issue["title"] for issue in forced_review["issues"]].count("未说明所属页面") == 1


def test_lint_detects_missing_terminal_role_and_acceptance(client, monkeypatch):
    project = _project(client, "P-CLOSE-LINT-FIELDS")
    requirement = _greenfield(
        client,
        project["id"],
        role=None,
        terminal=None,
        acceptance_overrides=[],
    )
    captured: dict = {}
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(verdict="gaps", issues=[_issue(requirement["id"])], captured=captured),
    )

    response = _run_closure(client, project["id"])
    assert response.status_code == 200, response.text
    review = response.json()["review"]
    assert review["verdict"] == "gaps"
    titles = [issue["title"] for issue in review["issues"]]
    for expected in ("未说明适用于哪些业务端", "未说明主要业务角色"):
        assert expected in titles
    assert all(
        issue["requirement_ids"] == [requirement["id"]]
        for issue in review["issues"]
        if issue["title"] != "缺少财务复核节点"
    )


def _write_memory(session: Session, tenant_id: str, project_id: str, **kwargs):
    from app.models import ProjectMemory

    row = ProjectMemory(tenant_id=tenant_id, project_id=project_id, **kwargs)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def test_waived_issue_is_filtered_and_verdict_converges(client, monkeypatch):
    """按豁免指纹过滤：被豁免的问题不再出现，剩余无阻断时终判收敛为 closed。"""
    from app.core.db import engine
    from app.services import closure_review_normalizer

    project = _project(client, "P-CLOSE-WAIVER")
    requirement = _greenfield(client, project["id"])
    issue = _issue(requirement["id"], "blocker")
    fingerprint = closure_review_normalizer.issue_fingerprint(
        issue["dimension"], issue["requirement_ids"], issue["title"]
    )
    with Session(engine) as session:
        project_row = session.get(Project, project["id"])
        assert project_row is not None
        _write_memory(
            session,
            project_row.tenant_id,
            project["id"],
            category="waiver",
            title=f"豁免：{issue['title']}",
            content="客户已确认接受该缺口，本期不处理。",
            scope_key=f"waiver:{fingerprint}",
            status="active",
            source="closure_review",
            source_ref={"issue_fingerprint": fingerprint, "issue_title": issue["title"]},
        )

    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(verdict="gaps", issues=[issue], summary="发现缺口。"),
    )
    first = _run_closure(client, project["id"])
    assert first.status_code == 200, first.text
    review = first.json()["review"]
    assert review["verdict"] == "closed", review
    assert review["issues"] == []
    assert review["waived_count"] == 1
    # 豁免记忆进快照参与 hash：豁免后旧报告 stale 由 hash 机制保证。
    audits = _closure_audits(project["id"])
    assert len(audits) == 1
    assert cast(dict[str, Any], audits[0].after)["waived_count"] == 1


def test_project_memory_partition_enters_scope_and_changes_hash(client, monkeypatch):
    """大项目记忆分层包进快照：L1 全量目录进 scope，新增记忆让旧质检 stale。"""
    from app.core.db import engine

    project = _project(client, "P-CLOSE-MEM-SCOPE")
    _greenfield(client, project["id"])
    with Session(engine) as session:
        project_row = session.get(Project, project["id"])
        assert project_row is not None
        tenant_id = project_row.tenant_id
        for index in range(5):
            _write_memory(
                session,
                tenant_id,
                project["id"],
                category="decision",
                title=f"拍板决策 {index}",
                content=f"订单退款必须走决策 {index} 的完整口径，直接影响范围与工时。",
                scope_key=f"topic:d{index}",
                status="active",
                source="human",
            )

    captured: dict = {}
    monkeypatch.setattr(closure_review_service, "_invoke_agent", _make_fake(captured=captured))
    response = _run_closure(client, project["id"])
    assert response.status_code == 200, response.text
    scope = captured["scope"]
    partition = scope["project_memory"]
    # L0 档案 + 5 条决策全部进目录（0 截断），且目录是紧凑索引（不带正文）。
    assert len(partition["l1_directory"]) == 6
    assert all("content" not in row for row in partition["l1_directory"])
    assert partition["l0_pinned"]["profile"]["content"].startswith("项目名称：")
    assert any("决策 3 的完整口径" in item["content"] for item in partition["l2_matched"]), (
        "与需求相关的决策全文应进 L2 关联包"
    )
    # 新增一条记忆 → hash 变化 → 旧质检标 stale。
    first_hash = response.json()["scope_hash"]
    assert response.json()["status"] == "current"
    with Session(engine) as session:
        project_row = session.get(Project, project["id"])
        assert project_row is not None
        _write_memory(
            session,
            tenant_id,
            project["id"],
            category="exclusion",
            title="不做：线下 Excel 导入",
            content="本期明确不做线下 Excel 批量导入。",
            scope_key="exclusion:excel",
            status="active",
            source="human",
        )
    stale = _closure(client, project["id"]).json()
    assert stale["status"] == "stale"
    assert stale["scope_hash"] != first_hash


def _seed_review_history(project_id: str, *, rounds: int, requirement_id: str) -> str:
    """直接写留痕构造历史轮次；返回构造问题的指纹。"""
    from datetime import UTC
    from datetime import datetime as dt

    from app.core.db import engine
    from app.services import closure_review_normalizer

    issue = _issue(requirement_id, "clarify")
    fingerprint = closure_review_normalizer.issue_fingerprint(
        issue["dimension"], issue["requirement_ids"], issue["title"]
    )
    with Session(engine) as session:
        project_row = session.get(Project, project_id)
        assert project_row is not None
        for index in range(rounds):
            session.add(
                AuditEvent(
                    tenant_id=project_row.tenant_id,
                    actor_id="tester",
                    role="admin",
                    at=dt.now(UTC),
                    object_type=AUDIT_OBJECT_TYPE,
                    object_id=project_id,
                    action="reviewed",
                    after={
                        "scope_hash": f"hash-{index}",
                        "verdict": "gaps",
                        "summary": f"第 {index + 1} 轮还有澄清项。",
                        "issues": [{**issue, "fingerprint": fingerprint}],
                        "model": "mock/old",
                        "reviewed_at": dt.now(UTC).isoformat(),
                        "requirement_hashes": {},
                        "round": index + 1,
                        "waived_count": 0,
                    },
                )
            )
        session.commit()
    return fingerprint


def test_round_three_strict_convergence_downgrades_clarify(client, monkeypatch):
    """第 3 轮严格收敛：模型再报的 clarify 不再阻断，自动降级为 suggestion 后闭环。"""
    project = _project(client, "P-CLOSE-ROUND3")
    requirement = _greenfield(client, project["id"])
    _seed_review_history(project["id"], rounds=2, requirement_id=requirement["id"])

    issue = _issue(requirement["id"], "clarify")
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(verdict="gaps", issues=[issue], summary="还有一个澄清项。"),
    )
    response = _run_closure(client, project["id"])
    assert response.status_code == 200, response.text
    body = response.json()
    review = body["review"]
    assert review["round"] == 3
    # 严格收敛：clarify 降级为 suggestion，终判 closed。
    assert review["verdict"] == "closed"
    assert review["issues"][0]["severity"] == "suggestion"


def test_round_three_never_downgrades_deterministic_issues(client, monkeypatch):
    """第 3 轮严格收敛只放宽模型新提的 clarify；确定性硬伤必须继续阻断 closed。"""
    project = _project(client, "P-CLOSE-ROUND3-HARD")
    # 缺角色、缺业务端、缺验收：linter 会产出 clarify 级确定性硬伤。
    requirement = _greenfield(
        client,
        project["id"],
        code="R-ROUND3-HARD",
        role=None,
        terminal=None,
        acceptance_overrides=[],
        layer="frontend",
        page_name=None,
    )
    _seed_review_history(project["id"], rounds=2, requirement_id=requirement["id"])

    # 模型自己也谎报 closed，且不再罗列任何问题。
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(verdict="closed", issues=[], summary="已是闭环。"),
    )
    response = _run_closure(client, project["id"])
    assert response.status_code == 200, response.text
    review = response.json()["review"]
    assert review["round"] == 3
    # 第 3 轮仍必须 gaps：缺角色/缺端/缺验收等确定性硬伤不得被降级或放行。
    assert review["verdict"] == "gaps", review
    severities = {issue["title"]: issue["severity"] for issue in review["issues"]}
    assert severities.get("未说明主要业务角色") in {"clarify", "blocker"}
    assert severities.get("未说明适用于哪些业务端") in {"clarify", "blocker"}
    assert severities.get("未说明所属页面") in {"clarify", "blocker"}


def test_closure_decision_memory_resolves_issue_and_withdraw_restores(client, monkeypatch):
    """质检补齐写入 closure:<fp> 决策记忆后，复审不再循环阻断；撤回记忆后恢复检查。"""
    project = _project(client, "P-CLOSE-RESOLVED-DECISION")
    requirement = _greenfield(client, project["id"], code="R-CLOSE-DEC")
    blocker = _issue(requirement["id"], "blocker")

    # 第 1 轮：模型报出 blocker，前端拿到服务端生成的稳定指纹。
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(verdict="gaps", issues=[blocker], summary="存在口径冲突。"),
    )
    first = _run_closure(client, project["id"])
    assert first.status_code == 200, first.text
    first_issue = first.json()["review"]["issues"][0]
    fp = first_issue["fingerprint"]
    assert isinstance(fp, str) and len(fp) == 12

    # 人工在质检里拍板写入决策记忆（scope_key=closure:<fp>）。
    created = client.post(
        f"/api/v1/projects/{project['id']}/memory",
        json={
            "category": "decision",
            "title": first_issue["title"],
            "content": "已确认口径：本期按最小范围执行，不新增额外审批。",
            "scope_key": f"closure:{fp}",
            "source": "human",
            "source_ref": {
                "origin": "closure_review_fix",
                "issue_title": first_issue["title"],
                "issue_fingerprint": fp,
                "requirement_ids": [requirement["id"]],
            },
        },
    )
    assert created.status_code == 200, created.text
    memory_id = created.json()["id"]

    # 第 2 轮：即使模型继续复读同一条 blocker，服务端按已拍板指纹过滤并收敛为 closed。
    captured: dict[str, Any] = {}
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(
            verdict="gaps",
            issues=[blocker],
            summary="模型仍在复读旧冲突。",
            captured=captured,
        ),
    )
    second = _run_closure(client, project["id"])
    assert second.status_code == 200, second.text
    second_review = second.json()["review"]
    assert second_review["verdict"] == "closed", second_review
    assert second_review["issues"] == []
    assert second_review["waived_count"] == 0
    assert fp in (captured.get("review_history") or {}).get("resolved_fingerprints", [])

    # 撤回该决策记忆后，同一问题必须立即恢复阻断（完全可逆）。
    withdrawn = client.post(f"/api/v1/projects/{project['id']}/memory/{memory_id}/withdraw")
    assert withdrawn.status_code == 200, withdrawn.text
    third = _run_closure(client, project["id"])
    assert third.status_code == 200, third.text
    assert third.json()["review"]["verdict"] == "gaps"
    assert [row["fingerprint"] for row in third.json()["review"]["issues"]] == [fp]


def test_closure_review_forwards_extra_instruction(client, monkeypatch):
    project = _project(client, "P-CLOSE-EXTRA")
    _greenfield(client, project["id"], code="R-CLOSE-EXTRA")
    captured: dict[str, Any] = {}
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        _make_fake(verdict="closed", issues=[], captured=captured),
    )
    res = _run_closure(
        client,
        project["id"],
        {"extra_instruction": "  重点核查退款异常与审批退回分支  "},
    )
    assert res.status_code == 200, res.text
    assert captured.get("extra_instruction") == "重点核查退款异常与审批退回分支"
