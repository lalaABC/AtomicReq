"""方案手动完善、先审查后批量估时与下游硬门禁契约测试。"""

from __future__ import annotations

from app.services import (
    ai_config_service,
    ai_estimate_service,
    ai_requirement_service,
    closure_review_service,
)
from fastapi.testclient import TestClient


def _create_project(client: TestClient, code: str) -> dict:
    resp = client.post(
        "/api/v1/projects",
        json={
            "code": code,
            "name": f"{code} 先审后估测试项目",
            "industry": "零售电商",
            "endpoints": ["admin", "mobile"],
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _create_atom(client: TestClient, code: str = "ATM-STD-GATE") -> dict:
    created = client.post(
        "/api/v1/atoms",
        json={
            "code": code,
            "name": "商品档案查询",
            "statement": "按名称与编码分页查询商品档案。",
            "module_path": "商品 / 档案",
            "scope": {"terminals": ["管理后台"], "roles": ["商品运营"]},
            "rules": ["商品编码唯一"],
            "estimate": {"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1},
            "acceptance": [
                {"scenario": "筛选商品", "then": "列表显示匹配商品", "category": "main"}
            ],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["current_version"]["id"]
    pub = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert pub.status_code == 200, pub.text
    return created.json()


def _readiness(client: TestClient, project_id: str) -> dict:
    resp = client.get(f"/api/v1/projects/{project_id}/closure-review/readiness")
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_greenfield_chat_and_manual_creation_stay_unestimated_until_review(
    bd_client: TestClient, monkeypatch
):
    """契约 1.A：对话装配与清单新建库外共创项时工时不设假兜底，留空待审查评估；
    标准项保留标准工时。"""
    project = _create_project(bd_client, "P-GATE-1A")
    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda _payload: {
            "ok": True,
            "model": "test/model",
            "data": {
                "reply": "已输出首版清单。",
                "questions": [],
                "system_features": [
                    {
                        "module_l1": "营销活动",
                        "module_l2": "拼团",
                        "name": "拼团超时自动成团",
                        "origin": "greenfield",
                        "priority": "P1",
                        "terminal": "mobile",
                        "role": "买家",
                        "layer": "both",
                        "page": "拼团活动详情页",
                        "description": "拼团即将过期时若人数达标自动成团。",
                        "acceptance": ["到达截止时间时满足成团条件自动变更为已成团"],
                    }
                ],
            },
        },
    )
    chat = bd_client.post(
        "/api/v1/agent/chat",
        json={"project_id": project["id"], "message": "加一个拼团超时自动成团"},
    )
    assert chat.status_code == 200, chat.text

    manual = bd_client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "origin": "greenfield",
            "name": "阶梯团退款分账校验",
            "custom_module_path": "营销活动 / 拼团",
            "terminal": "admin",
            "role": "财务",
            "layer": "backend",
            "description": "退单时同步扣减推广佣金。",
            "acceptance_overrides": [
                {"scenario": "退单扣佣", "then": "佣金回退", "category": "main"}
            ],
        },
    )
    assert manual.status_code == 200, manual.text

    detail = bd_client.get(f"/api/v1/projects/{project['id']}").json()
    assert len(detail["requirements"]) == 2
    for row in detail["requirements"]:
        assert row["estimate"] == {}
        assert row["estimate_total"] == 0.0
    assert detail["total_hours"] == 0.0

    readiness = _readiness(bd_client, project["id"])
    assert readiness["closure_status"] == "unreviewed"
    assert readiness["closure_passed"] is False
    assert readiness["pending_estimate_count"] == 2
    assert readiness["ready"] is False


def test_review_and_estimate_sequence_and_downstream_hard_gates(
    client: TestClient, bd_client: TestClient, monkeypatch
):
    """契约：未闭环或仍有待估共创时严禁批量估时、规划/生成原型、生成正式版文档、提交评审；闭环后自动批量估时并全部放行。"""
    atom = _create_atom(client, "ATM-GATE-STD")
    project = _create_project(bd_client, "P-GATE-E2E")
    project_id = project["id"]

    # 1 项标准复用功能（保留 7h） + 1 项库外共创（初始 0h 待审查评估）
    std_req = bd_client.post(
        f"/api/v1/projects/{project_id}/requirements",
        json={"code": "R-STD-1", "atom_version_id": atom["current_version"]["id"]},
    )
    assert std_req.status_code == 200, std_req.text
    gf_req = bd_client.post(
        f"/api/v1/projects/{project_id}/requirements",
        json={
            "origin": "greenfield",
            "name": "会员积分转赠规则",
            "custom_module_path": "会员 / 积分",
            "terminal": "mobile",
            "role": "会员",
            "layer": "frontend",
            "page_name": "积分转赠页",
            "description": "支持好友之间转赠可用积分。",
            "acceptance_overrides": [
                {"scenario": "转赠成功", "then": "双方积分实时变化", "category": "main"}
            ],
        },
    )
    assert gf_req.status_code == 200, gf_req.text
    gf_id = gf_req.json()["id"]

    # 创建原型壳（建壳不拦，但规划和生成必须硬卡）
    monkeypatch.setattr(ai_config_service, "model_available", lambda *_a, **_kw: (True, ""))
    proto = bd_client.post(
        "/api/v1/prototypes",
        json={"project_id": project_id, "name": "门禁测试原型"},
    ).json()

    # 下游硬卡验证 1：未发起逻辑审查时，原型规划/生成、批量估时、定稿送审、正式文档均被拦截
    assert (
        bd_client.post(
            f"/api/v1/prototypes/{proto['id']}/runs", json={"mode": "plan", "prompt": "生成"}
        ).status_code
        == 409
    )
    assert (
        bd_client.post(
            f"/api/v1/prototypes/{proto['id']}/runs", json={"mode": "generate", "prompt": "生成"}
        ).status_code
        == 409
    )
    assert bd_client.post(f"/api/v1/projects/{project_id}/reviews", json={}).status_code == 409
    assert (
        bd_client.post(
            f"/api/v1/projects/{project_id}/closure-review/estimate-pending", json={}
        ).status_code
        == 409
    )
    preview = bd_client.get(f"/api/v1/projects/{project_id}/export/preview").json()
    assert preview["generation"]["can_finalize"] is False
    assert preview["generation"]["blocker_kind"] == "readiness"

    # 联合接口第 1 轮返回 gaps：不触发工时估算，依然被卡
    estimate_calls: list[dict] = []
    monkeypatch.setattr(
        ai_estimate_service,
        "_invoke_estimate",
        lambda payload: (
            estimate_calls.append(payload)
            or {
                "ok": True,
                "model": "test/est",
                "data": {
                    "estimate": {"product": 1, "design": 1, "frontend": 3, "backend": 4, "test": 1},
                    "reason": "常规复杂度",
                },
            }
        ),
    )
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        lambda _payload: {
            "ok": True,
            "model": "test/closure",
            "data": {
                "verdict": "gaps",
                "summary": "缺少转赠上限说明",
                "issues": [
                    {
                        "title": "未说明单日转赠上限",
                        "dimension": "前置数据与规则",
                        "severity": "clarify",
                        "requirement_ids": [gf_id],
                        "evidence": "未写上限",
                        "suggestion": "补充每日限额",
                        "suggested_answers": [
                            "每人每日最多转赠 500 积分",
                            "暂不限制单日转赠上限",
                        ],
                    }
                ],
            },
        },
    )
    round1 = bd_client.post(
        f"/api/v1/projects/{project_id}/closure-review/review-and-estimate",
        json={},
    )
    assert round1.status_code == 200, round1.text
    assert round1.json()["review"]["verdict"] == "gaps"
    assert round1.json()["estimation"] is None
    assert round1.json()["readiness"]["ready"] is False
    assert estimate_calls == []
    assert bd_client.post(f"/api/v1/projects/{project_id}/reviews", json={}).status_code == 409

    # 用户补充完善描述后，商务（无 estimate.edit 权限）点击「复审并评估工时」通过
    # -> 自动算出共创 10h（只调用共创项，不碰标准项）
    patched = bd_client.patch(
        f"/api/v1/projects/{project_id}/requirements/{gf_id}",
        json={"description": "支持好友之间转赠可用积分，每人每日上限 500 积分。"},
    )
    assert patched.status_code == 200, patched.text
    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        lambda _payload: {
            "ok": True,
            "model": "test/closure",
            "data": {"verdict": "closed", "summary": "逻辑已闭环", "issues": []},
        },
    )
    round2 = bd_client.post(
        f"/api/v1/projects/{project_id}/closure-review/review-and-estimate",
        json={},
    )
    assert round2.status_code == 200, round2.text
    body = round2.json()
    assert body["status"] == "current"
    assert body["review"]["verdict"] == "closed"
    assert body["estimation"]["estimated_count"] == 1
    assert body["estimation"]["failed_count"] == 0
    assert body["readiness"]["ready"] is True
    assert len(estimate_calls) == 1
    assert estimate_calls[0]["requirement"]["name"] == "会员积分转赠规则"

    # 总工时 = 标准 7h + 共创 10h = 17h；且下游原型与定稿送审全部放行
    detail = bd_client.get(f"/api/v1/projects/{project_id}").json()
    assert detail["total_hours"] == 17.0
    assert (
        bd_client.get(f"/api/v1/projects/{project_id}/export/preview").json()["generation"][
            "can_finalize"
        ]
        is True
    )
    assert (
        bd_client.post(
            f"/api/v1/prototypes/{proto['id']}/runs", json={"mode": "generate", "prompt": "生成"}
        ).status_code
        == 200
    )
    assert (
        bd_client.post(
            f"/api/v1/projects/{project_id}/reviews", json={"comment": "已完善并评估"}
        ).status_code
        == 200
    )


def test_partial_estimation_failure_keeps_gate_blocked_until_retried(
    bd_client: TestClient, monkeypatch
):
    """契约：部分共创项估时失败时已成功项落库、失败项不丢、下游继续卡住，直到重试全部成功。"""
    project = _create_project(bd_client, "P-GATE-RETRY")
    project_id = project["id"]
    for idx in range(2):
        r = bd_client.post(
            f"/api/v1/projects/{project_id}/requirements",
            json={
                "origin": "greenfield",
                "name": f"自定义风控规则{idx + 1}",
                "custom_module_path": "风控 / 规则",
                "terminal": "admin",
                "role": "风控专员",
                "layer": "backend",
                "acceptance_overrides": [
                    {"scenario": "触发风控", "then": "拦截并留痕", "category": "main"}
                ],
            },
        )
        assert r.status_code == 200, r.text

    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        lambda _payload: {
            "ok": True,
            "model": "test/closure",
            "data": {"verdict": "closed", "summary": "逻辑闭环", "issues": []},
        },
    )

    # 第一项成功，第二项模拟模型超时失败
    def _flaky_http(payload):
        if "规则2" in payload["requirement"]["name"]:
            raise ai_estimate_service._model_error("模拟模型超时")
        return {
            "ok": True,
            "model": "test/est",
            "data": {
                "estimate": {"product": 1, "design": 0, "frontend": 0, "backend": 4, "test": 1},
                "reason": "ok",
            },
        }

    monkeypatch.setattr(ai_estimate_service, "_invoke_estimate", _flaky_http)
    first = bd_client.post(
        f"/api/v1/projects/{project_id}/closure-review/review-and-estimate", json={}
    )
    assert first.status_code == 200, first.text
    res = first.json()
    assert res["estimation"]["estimated_count"] == 1
    assert res["estimation"]["failed_count"] == 1
    assert res["readiness"]["ready"] is False
    assert bd_client.post(f"/api/v1/projects/{project_id}/reviews", json={}).status_code == 409

    # 重试仅补第 2 项即可通过就绪检查
    monkeypatch.setattr(
        ai_estimate_service,
        "_invoke_estimate",
        lambda payload: {
            "ok": True,
            "model": "test/est",
            "data": {
                "estimate": {"product": 1, "design": 0, "frontend": 0, "backend": 5, "test": 2},
                "reason": "ok",
            },
        },
    )
    retried = bd_client.post(
        f"/api/v1/projects/{project_id}/closure-review/estimate-pending", json={}
    )
    assert retried.status_code == 200, retried.text
    assert retried.json()["estimated_count"] == 1
    assert retried.json()["failed_count"] == 0
    assert retried.json()["readiness"]["ready"] is True
    assert bd_client.post(f"/api/v1/projects/{project_id}/reviews", json={}).status_code == 200
