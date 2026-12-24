"""Contract tests for G6 (prototype lock), G5 (rule/process extensions), G4 (promotion ROI)."""

import os
from unittest import mock
from uuid import uuid4

from app import models as models_pkg
from app.core.actor import ROLE_ADMIN, Actor
from app.core.db import engine
from app.models import Tenant
from app.prototype import agent_bridge
from app.services import (
    ai_config_service,
    ai_growth_service,
    audit_service,
    closure_review_service,
    prototype_revision_service,
)
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from sqlmodel import Session, select

SAMPLE_PAGE_HTML = (
    '<main data-region="data-table">'
    "<h1>工单管理列表</h1>"
    "<table><tr><td>WO-01</td></tr></table>"
    "</main>"
)


def _create_prototype(client) -> dict:
    project = client.post(
        "/api/v1/projects",
        json={"code": f"P-LOCK-{uuid4().hex[:6]}", "name": "人工精修锁测试项目"},
    )
    assert project.status_code == 200, project.text
    project_id = project.json()["id"]
    req_resp = client.post(
        f"/api/v1/projects/{project_id}/requirements",
        json={"origin": "greenfield", "name": "工单管理列表", "estimate": {"backend": 4}},
    )
    assert req_resp.status_code == 200, req_resp.text
    with Session(engine) as session:
        tenant_id = session.exec(select(Tenant).where(Tenant.code == "default")).one().id
        actor = Actor(user_id="dev-admin", tenant_id=tenant_id, role=ROLE_ADMIN)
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
    resp = client.post(
        "/api/v1/prototypes",
        json={"project_id": project_id, "name": "演示原型"},
    )
    assert resp.status_code == 200, resp.text
    proto = resp.json()
    injected = {
        "PROTOTYPE_TENANT_ID": tenant_id,
        "PROTOTYPE_PROJECT_ID": project.json()["id"],
        "PROTOTYPE_ID": proto["id"],
    }
    with mock.patch.dict(os.environ, injected):
        assert agent_bridge.dispatch(
            {
                "action": "write_page",
                "id": "A02",
                "title": "工单管理列表",
                "module": "工单管理",
                "html": SAMPLE_PAGE_HTML,
                "planApproved": True,
            }
        )["ok"]
    return client.get(f"/api/v1/prototypes/{proto['id']}").json()


def test_prototype_manual_lock_blocks_revise_and_batch_regenerate_until_unlocked(
    client, monkeypatch
):
    proto = _create_prototype(client)
    proto_id = proto["id"]
    assert proto["locked_pages"] == []
    assert proto["lockedPages"] == []

    # 1. Single-page lock on A02
    locked = client.post(f"/api/v1/prototypes/{proto_id}/pages/A02/lock")
    assert locked.status_code == 200, locked.text
    assert locked.json()["locked_pages"] == ["A02"]

    detail = client.get(f"/api/v1/prototypes/{proto_id}")
    assert detail.status_code == 200
    assert detail.json()["locked_pages"] == ["A02"]

    # 2. Single-page revise on locked page must return 409
    revise_blocked = client.post(
        f"/api/v1/prototypes/{proto_id}/revise",
        json={"pageId": "A02", "scope": "page", "instruction": "尝试覆盖已锁页面"},
    )
    assert revise_blocked.status_code == 409, revise_blocked.text
    body = revise_blocked.json()["error"]
    assert body["code"] == "PROTOTYPE_PAGE_LOCKED"
    assert "页面已启用人工精修锁，请先解锁再重绘" in body["message"]

    # 3. Batch generate run overlapping locked page A02 must return 409
    monkeypatch.setattr(ai_config_service, "model_available", lambda *_a, **_kw: (True, ""))
    gen_run = client.post(
        f"/api/v1/prototypes/{proto_id}/runs",
        json={"mode": "generate", "prompt": "重绘工单页面"},
    )
    assert gen_run.status_code == 200, gen_run.text
    approved = client.post(
        f"/api/v1/prototypes/{proto_id}/runs/{gen_run.json()['id']}/approve",
        json={"pages": ["A02"], "endpoints": ["admin"]},
    )
    assert approved.status_code == 200, approved.text
    gen_exec = client.post(f"/api/v1/prototypes/{proto_id}/runs/{gen_run.json()['id']}/execute")
    assert gen_exec.status_code == 409, gen_exec.text
    assert gen_exec.json()["error"]["code"] == "PROTOTYPE_PAGE_LOCKED"

    # 4. Unlock A02 -> revise is now allowed
    unlocked = client.delete(f"/api/v1/prototypes/{proto_id}/pages/A02/lock")
    assert unlocked.status_code == 200, unlocked.text
    assert unlocked.json()["locked_pages"] == []

    monkeypatch.setattr(
        prototype_revision_service,
        "invoke_agent_revise",
        lambda *_a, **_kw: {"pageId": "A02", "changed": True},
    )
    revise_ok = client.post(
        f"/api/v1/prototypes/{proto_id}/revise",
        json={"pageId": "A02", "scope": "page", "instruction": "解锁后增加筛选列"},
    )
    assert revise_ok.status_code == 200, revise_ok.text

    # 6. Bulk PUT locked-pages deduplicates & updates cleanly
    bulk_set = client.put(
        f"/api/v1/prototypes/{proto_id}/locked-pages",
        json={"locked_pages": ["A01", "A02", "A02", " "]},
    )
    assert bulk_set.status_code == 200, bulk_set.text
    assert bulk_set.json()["locked_pages"] == ["A01", "A02"]

    bulk_clear = client.put(
        f"/api/v1/prototypes/{proto_id}/locked-pages",
        json={"locked_pages": []},
    )
    assert bulk_clear.status_code == 200, bulk_clear.text
    assert bulk_clear.json()["locked_pages"] == []


def test_rule_binding_supports_industry_solution(client):
    rule_resp = client.post(
        "/api/v1/rules",
        json={
            "code": "RL-COLDCHAIN-TEMP",
            "name": "多温层超温告警规则",
            "rule_type": "validation",
            "scope": "industry",
            "statement": "冷链运输车厢温度超过设定阈值持续 5 分钟自动触发告警",
            "default_params": {"max_temp_c": -18, "duration_min": 5},
            "severity": "blocking",
        },
    )
    assert rule_resp.status_code == 200, rule_resp.text
    rule_id = rule_resp.json()["id"]

    # Create real IndustrySolution row if merged, otherwise use a solution ID
    industry_solution_cls = getattr(models_pkg, "IndustrySolution", None)
    if industry_solution_cls is not None:
        with Session(engine) as session:
            tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
            assert tenant is not None
            sol = industry_solution_cls(
                tenant_id=tenant.id,
                industry_name="冷链物流",
                code=f"SOL-CC-{uuid4().hex[:6]}",
                name="冷链物流全渠道方案",
            )
            session.add(sol)
            session.commit()
            session.refresh(sol)
            target_id = sol.id
    else:
        target_id = "sol_coldchain_baseline"

    binding_resp = client.post(
        f"/api/v1/rules/{rule_id}/bindings",
        json={
            "target_type": "industry_solution",
            "target_id": target_id,
            "priority": 10,
            "required": True,
        },
    )
    assert binding_resp.status_code == 200, binding_resp.text
    assert binding_resp.json()["target_type"] == "industry_solution"
    assert binding_resp.json()["target_id"] == target_id

    applicable = client.get(
        "/api/v1/rules/applicable",
        params={"target_type": "industry_solution", "target_id": target_id},
    )
    assert applicable.status_code == 200, applicable.text
    assert any(item["code"] == "RL-COLDCHAIN-TEMP" for item in applicable.json())


def test_process_persists_sla_policy_and_reject_branch(client):
    created = client.post(
        "/api/v1/processes",
        json={
            "code": "FL-REFUND-APPROVAL",
            "name": "大额退款多级审批流程",
            "description": "超过 5000 元的退款需财务与总监双审",
            "sla_policy": "24 小时未审批自动提醒，48 小时自动升级至分管副总",
            "steps": [
                {
                    "seq": 1,
                    "step_key": "apply",
                    "step_type": "requirement",
                    "role": "客服专员",
                    "next_step_key": "finance_review",
                    "reject_branch": None,
                },
                {
                    "seq": 2,
                    "step_key": "finance_review",
                    "step_type": "approval",
                    "role": "财务审核",
                    "next_step_key": "director_review",
                    "reject_branch": "驳回至客服专员补充凭证并通知客户",
                },
                {
                    "seq": 3,
                    "step_key": "director_review",
                    "step_type": "approval",
                    "role": "业务总监",
                    "reject_branch": "驳回并终止退款，记录仲裁原因",
                },
            ],
        },
    )
    assert created.status_code == 200, created.text
    data = created.json()
    assert data["sla_policy"] == "24 小时未审批自动提醒，48 小时自动升级至分管副总"
    steps_by_key = {s["step_key"]: s for s in data["steps"]}
    assert steps_by_key["finance_review"]["reject_branch"] == "驳回至客服专员补充凭证并通知客户"
    assert steps_by_key["director_review"]["reject_branch"] == "驳回并终止退款，记录仲裁原因"

    # Patch sla_policy only -> bumps version, updates sla_policy, preserves reject_branch on steps
    updated = client.patch(
        f"/api/v1/processes/{data['id']}",
        json={"sla_policy": "12 小时超时自动升级至值班经理"},
    )
    assert updated.status_code == 200, updated.text
    updated_data = updated.json()
    assert updated_data["version"] == "1.0.1"
    assert updated_data["sla_policy"] == "12 小时超时自动升级至值班经理"
    updated_steps = {s["step_key"]: s for s in updated_data["steps"]}
    assert updated_steps["finance_review"]["reject_branch"] == "驳回至客服专员补充凭证并通知客户"

    fetched = client.get(f"/api/v1/processes/{data['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["sla_policy"] == "12 小时超时自动升级至值班经理"


def test_candidate_promotion_type_and_roi_recalculation(client, monkeypatch):
    # 1. Verify ai_growth_service.draft_candidate structures promotion_type & ROI
    monkeypatch.setattr(
        ai_growth_service,
        "_invoke_agent",
        lambda raw_text, project_id, model, **kwargs: {
            "ok": True,
            "model": "mock-growth",
            "data": {
                "code": "SOL-AI-KB",
                "name": "AI 大模型知识库与智能客服平台",
                "statement": "支持多源文档向量化检索与坐席协同应答",
                "module_path": "智能客服/知识库",
                "sanitized_text": "需要沉淀一套 AI 知识库与智能客服平台行业方案",
                "reply": "可作为行业方案入库",
                "acceptance": ["坐席能检索到多源文档并协同应答"],
                "promotion_type": "solution_package",
                "estimate": {
                    "product": 16,
                    "design": 8,
                    "frontend": 24,
                    "backend": 40,
                    "test": 12,
                },
                "reuse_factor": 0.32,
                "confidence": 0.91,
            },
        },
    )
    draft_resp = client.post(
        "/api/v1/candidates/draft",
        json={"raw_text": "需要沉淀一套 AI 知识库与智能客服平台行业方案"},
    )
    assert draft_resp.status_code == 200, draft_resp.text
    cand = draft_resp.json()
    cand_id = cand["id"]
    assert cand["promotion_type"] == "solution_package"
    assert cand["draft"]["promotion_type"] == "solution_package"
    assert cand["draft"]["roi"] == {
        "original_hours": 100.0,
        "reuse_factor": 0.32,
        "reuse_hours": 32.0,
        "saved_hours": 68.0,
        "saved_days": 8.5,
        "efficiency_pct": 68.0,
    }

    # 2. Switch reuse_factor to 25% (0.25)
    r25 = client.patch(f"/api/v1/candidates/{cand_id}", json={"reuse_factor": 0.25})
    assert r25.status_code == 200, r25.text
    assert r25.json()["draft"]["roi"] == {
        "original_hours": 100.0,
        "reuse_factor": 0.25,
        "reuse_hours": 25.0,
        "saved_hours": 75.0,
        "saved_days": 9.38,
        "efficiency_pct": 75.0,
    }

    # 3. Switch reuse_factor to 50% (0.50)
    r50 = client.patch(f"/api/v1/candidates/{cand_id}", json={"reuse_factor": 0.50})
    assert r50.status_code == 200, r50.text
    assert r50.json()["draft"]["roi"] == {
        "original_hours": 100.0,
        "reuse_factor": 0.50,
        "reuse_hours": 50.0,
        "saved_hours": 50.0,
        "saved_days": 6.25,
        "efficiency_pct": 50.0,
    }

    # 4. Update estimate & switch promotion_type across valid types -> ROI recalculates
    r_est = client.patch(
        f"/api/v1/candidates/{cand_id}",
        json={
            "promotion_type": "feature_variant",
            "estimate": {"product": 4, "design": 4, "frontend": 16, "backend": 24, "test": 12},
            "reuse_factor": 0.32,
        },
    )
    assert r_est.status_code == 200, r_est.text
    assert r_est.json()["draft"]["promotion_type"] == "feature_variant"
    assert r_est.json()["draft"]["roi"] == {
        "original_hours": 60.0,
        "reuse_factor": 0.32,
        "reuse_hours": 19.2,
        "saved_hours": 40.8,
        "saved_days": 5.1,
        "efficiency_pct": 68.0,
    }

    # 5. Verify all remaining promotion types are accepted
    for ptype in ("standard_feature", "business_rule", "business_process", "customer_private"):
        resp = client.patch(f"/api/v1/candidates/{cand_id}", json={"promotion_type": ptype})
        assert resp.status_code == 200, resp.text
        assert resp.json()["draft"]["promotion_type"] == ptype

    # 6. Persisted when re-fetched
    fetched = client.get(f"/api/v1/candidates/{cand_id}")
    assert fetched.status_code == 200
    assert fetched.json()["draft"]["promotion_type"] == "customer_private"
    assert fetched.json()["draft"]["roi"]["original_hours"] == 60.0
