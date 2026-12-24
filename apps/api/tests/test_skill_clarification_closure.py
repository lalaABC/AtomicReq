"""澄清问答结构化、无冲突自动入表与闭环建议答复的契约测试。"""

from __future__ import annotations

from app.core.db import engine
from app.models import AgentAssemblyRun, Tenant
from app.services import (
    ai_requirement_service,
    closure_review_model,
    closure_review_service,
    confirmation,
)
from app.services.ai_requirement_reply import parse_model_reply
from sqlmodel import Session, select
from tests.test_agent_assembly import _atom, _seed_assets, _seed_template


def _create_project(client, code: str = "P-SKILL-CLARIFY") -> dict:
    response = client.post("/api/v1/projects", json={"code": code, "name": "澄清闭环测试项目"})
    assert response.status_code == 200, response.text
    return response.json()


def test_parse_model_reply_normalizes_and_caps_structured_questions():
    """结构化澄清问题解析：兼容旧字符串、过滤空选项，题数与选项数上限读后台硬规则。"""
    parsed = parse_model_reply(
        {
            "model": "test/model",
            "data": {
                "reply": "请先确认以下业务口径。",
                "questions": [
                    "旧版纯文本必答题",
                    {
                        "question": "是否需要支持多门店调拨？",
                        "why": "涉及调拨单与库存锁定工时",
                        "required": False,
                        "options": [
                            {"label": "需要调拨", "value": "需要跨店调拨", "impact": "+12h"},
                            {"label": "暂不需要", "value": "仅单店独立库存", "impact": "+0h"},
                            {"label": "", "value": "非法空标签应跳过"},
                            {"label": "有效3", "value": "v3"},
                            {"label": "有效4", "value": "v4"},
                            {"label": "超出4项应截断", "value": "v5"},
                        ],
                    },
                    {"question": "   "},
                    {"question": "问题3"},
                    {"question": "问题4"},
                    {"question": "问题5应被上限4条截断"},
                ],
            },
        },
        "fallback/model",
    )
    assert parsed.phase == "clarify"
    assert len(parsed.questions) == 4
    assert parsed.questions[0] == {
        "question": "旧版纯文本必答题",
        "why": None,
        "options": [],
        "required": True,
    }
    assert parsed.questions[1] == {
        "question": "是否需要支持多门店调拨？",
        "why": "涉及调拨单与库存锁定工时",
        "required": False,
        "options": [
            {"label": "需要调拨", "value": "需要跨店调拨", "impact": "+12h"},
            {"label": "暂不需要", "value": "仅单店独立库存", "impact": "+0h"},
            {"label": "有效3", "value": "v3", "impact": None},
        ],
    }


def test_clarify_phase_no_error_and_structured_question_answer_loop(client, monkeypatch):
    """clarify 轮次不报空意图错；新旧问题统一透传并走通答题与 resolve-defaults 门禁。"""
    project = _create_project(client, "P-CLARIFY-LOOP")
    project_id = project["id"]
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        legacy_run = AgentAssemblyRun(
            tenant_id=tenant.id,
            project_id=project_id,
            input_text="历史轮次",
            assistant_questions=["旧版纯文本问题"],
            status="pending_review",
        )
        session.add(legacy_run)
        session.commit()
        legacy_run_id = legacy_run.id

    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda _payload: {
            "ok": True,
            "model": "test/clarify",
            "data": {
                "phase": "clarify",
                "reply": "先帮您确认两个关键范围问题。",
                "questions": [
                    {
                        "question": "是否需要积分商城？",
                        "why": "影响会员营销模块工时",
                        "required": True,
                        "options": [
                            {
                                "label": "一期就上积分商城",
                                "value": "一期需要积分商城，可兑换商品",
                                "impact": "+16h",
                            },
                            {
                                "label": "一期先不做积分",
                                "value": "一期不做积分商城，后续再评估",
                                "impact": "+0h",
                            },
                        ],
                    },
                    {
                        "question": "是否预留英文版？",
                        "why": "可选项，不影响主体结构",
                        "required": False,
                        "options": [
                            {
                                "label": "预留语言切换入口",
                                "value": "页面预留语言切换入口，本期只出中文",
                            },
                            {
                                "label": "暂不预留英文版",
                                "value": "本期只做中文，不预留语言切换",
                            },
                        ],
                    },
                ],
            },
        },
    )
    chat_resp = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project_id, "message": "我想做个会员零售小程序"},
    )
    assert chat_resp.status_code == 200, chat_resp.text
    chat_body = chat_resp.json()
    clarify_run = chat_body["run"]
    assert clarify_run["status"] == "pending_review"
    assert clarify_run["error"] is None
    assert clarify_run["intent"]["phase"] == "clarify"
    assert chat_body["auto_applied_count"] == 0

    rows = client.get(f"/api/v1/projects/{project_id}/confirmation-questions").json()
    assert len(rows) == 3
    assert confirmation.evidence_status(rows) == "recorded"

    legacy_q = next(r for r in rows if r["run_id"] == legacy_run_id)
    assert legacy_q["question"] == "旧版纯文本问题"
    assert legacy_q["why"] is None and legacy_q["options"] == [] and legacy_q["required"] is True

    required_q = next(r for r in rows if r["run_id"] == clarify_run["id"] and r["index"] == 0)
    optional_q = next(r for r in rows if r["run_id"] == clarify_run["id"] and r["index"] == 1)
    assert required_q["why"] == "影响会员营销模块工时" and len(required_q["options"]) == 2
    assert required_q["required"] is True and optional_q["required"] is False

    # 门禁只计算必答题（旧必答 + 新必答 = 2，不把 required=False 算入未答）
    state_before = client.get(f"/api/v1/projects/{project_id}/confirmation-questions/state").json()
    assert state_before["unresolved_count"] == 2

    patch_resp = client.patch(
        f"/api/v1/projects/{project_id}/confirmation-questions/{clarify_run['id']}/0",
        json={"answer": "一期需要积分商城"},
    )
    assert patch_resp.status_code == 200, patch_resp.text
    assert patch_resp.json()["answer"] == "一期需要积分商城"

    # resolve-defaults 只处理尚未解答的必答题（1 条），不误把 required=False 的选答题算成必答
    resolved = client.post(
        f"/api/v1/projects/{project_id}/confirmation-questions/resolve-defaults",
        json={"keep_latest": 0},
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json() == {"resolved_count": 1, "remaining_required": 0}

    state_after = client.get(f"/api/v1/projects/{project_id}/confirmation-questions/state").json()
    assert state_after["unresolved_count"] == 0
    assert state_after["first_unresolved"] is None


def test_structured_question_answers_write_back_project_endpoints_and_tech_stack(client):
    """endpoints / tech_stack 结构化问题的答案保存后同步写回项目属性。"""
    project = _create_project(client, "P-STRUCT-WRITE")
    project_id = project["id"]
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        run = AgentAssemblyRun(
            tenant_id=tenant.id,
            project_id=project_id,
            input_text="澄清终端与技术栈",
            assistant_questions=[
                {
                    "question": "本期要覆盖哪些使用端？",
                    "why": "决定端上实现与工时",
                    "required": True,
                    "kind": "endpoints",
                },
                {
                    "question": "后端、客户端与管理端用什么技术栈？",
                    "why": "决定复用方案与定制工时",
                    "required": True,
                    "kind": "tech_stack",
                },
            ],
            status="pending_review",
        )
        session.add(run)
        session.commit()
        run_id = run.id
    rows = client.get(f"/api/v1/projects/{project_id}/confirmation-questions").json()
    assert [row.get("kind") for row in rows] == ["endpoints", "tech_stack"]
    first = client.patch(
        f"/api/v1/projects/{project_id}/confirmation-questions/{run_id}/0",
        json={"answer": "PC Web 管理后台、微信小程序"},
    )
    assert first.status_code == 200, first.text
    second = client.patch(
        f"/api/v1/projects/{project_id}/confirmation-questions/{run_id}/1",
        json={"answer": "后端：PHP；客户端：Uni-app；管理端：Vue 3"},
    )
    assert second.status_code == 200, second.text
    detail = client.get(f"/api/v1/projects/{project_id}").json()
    assert detail["endpoints"] == ["PC Web 管理后台", "微信小程序"]
    assert detail["tech_stack"] == ["PHP", "Uni-app", "Vue 3"]


def test_assemble_auto_applies_clean_add_only_and_keeps_changes_or_missing_slots(
    client, monkeypatch
):
    """phase=assemble 下无冲突新增直接入表；update/remove 或缺失槽位候选仍待人工确认。"""
    _seed_template(client)
    _seed_assets()
    atom = _atom(client)
    templates = {row["code"]: row for row in client.get("/api/v1/capabilities/templates").json()}
    binding = client.post(
        "/api/v1/capabilities/bindings",
        json={
            "atom_id": atom["id"],
            "template_id": templates["CAP-CREATE-RECORD"]["id"],
            "object_type": "商品",
        },
    )
    assert binding.status_code == 200, binding.text

    project = _create_project(client, "P-AUTO-APPLY")
    project_id = project["id"]

    # 第一轮：2 条干净新增（含 P0 优先级保留）+ 1 条缺失 permission 槽位的 intent 候选
    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda _payload: {
            "ok": True,
            "model": "test/assemble",
            "data": {
                "phase": "assemble",
                "reply": "已为您生成功能清单。",
                "questions": [],
                "system_features": [
                    {
                        "module_l1": "订单中心",
                        "module_l2": "下单",
                        "name": "扫码下单",
                        "origin": "greenfield",
                        "priority": "P0",
                        "terminal": "微信小程序",
                        "role": "门店店员",
                        "layer": "frontend",
                        "page": "扫码下单页",
                        "acceptance": ["扫码后提交订单，订单列表显示新订单"],
                        "description": "门店扫码下单",
                        "estimate": {
                            "product": 2,
                            "design": 1,
                            "frontend": 3,
                            "backend": 4,
                            "test": 2,
                        },
                    },
                    {
                        "module_l1": "订单中心",
                        "module_l2": "退款",
                        "name": "退款申请",
                        "origin": "greenfield",
                        "priority": "P1",
                        "terminal": "微信小程序",
                        "role": "门店店员",
                        "layer": "frontend",
                        "page": "退款申请页",
                        "acceptance": ["提交退款申请后，退款列表显示该申请"],
                        "description": "发起退款申请",
                        "estimate": {
                            "product": 1,
                            "design": 1,
                            "frontend": 2,
                            "backend": 2,
                            "test": 1,
                        },
                    },
                ],
                "intents": [
                    {
                        "action": "create",
                        "object": "商品",
                        "config": {"fields": ["名称", "价格"]},
                    }
                ],
            },
        },
    )
    first = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project_id, "message": "需要扫码下单、退款申请和新增商品"},
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["auto_applied_count"] == 2
    assert body["run"]["status"] == "review_required"

    by_label = {c["object_label"]: c for c in body["candidates"]}
    assert by_label["扫码下单"]["status"] == "approved"
    assert by_label["退款申请"]["status"] == "approved"
    assert by_label["商品"]["status"] == "review_required"
    assert "permission" in by_label["商品"]["missing_slots"]

    reqs = client.get(f"/api/v1/projects/{project_id}/requirements").json()
    assert {r["name"] for r in reqs} == {"扫码下单", "退款申请"}
    scan_req = next(r for r in reqs if r["name"] == "扫码下单")
    assert scan_req["priority"] == "P0"
    assert scan_req["custom_module_path"] == "订单中心 / 下单"

    # 第二轮：同时提议 update 既有需求 + remove 既有需求 + 1 条新功能 add
    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda _payload: {
            "ok": True,
            "model": "test/assemble",
            "data": {
                "phase": "assemble",
                "reply": "已按变更要求调整清单。",
                "questions": [],
                "system_features": [
                    {
                        "module_l1": "订单中心",
                        "module_l2": "下单",
                        "name": "扫码下单（支持优惠券）",
                        "op": "update",
                        "target_code": scan_req["code"],
                        "priority": "P0",
                    },
                    {
                        "module_l1": "订单中心",
                        "module_l2": "退款",
                        "name": "退款申请",
                        "op": "remove",
                        "target_name": "退款申请",
                    },
                    {
                        "module_l1": "会员中心",
                        "module_l2": "积分",
                        "name": "积分明细查询",
                        "origin": "greenfield",
                        "priority": "P2",
                        "terminal": "微信小程序",
                        "role": "会员",
                        "layer": "frontend",
                        "page": "积分明细页",
                        "acceptance": ["打开积分明细页可看到每笔积分变动记录"],
                        "estimate": {
                            "product": 1,
                            "design": 1,
                            "frontend": 2,
                            "backend": 2,
                            "test": 1,
                        },
                    },
                ],
            },
        },
    )
    second = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project_id, "message": "扫码下单加优惠券、去掉退款、加上积分查询"},
    )
    assert second.status_code == 200, second.text
    sec_body = second.json()
    assert sec_body["auto_applied_count"] == 1
    assert sec_body["run"]["status"] == "pending_review"
    sec_by_label = {c["object_label"]: c for c in sec_body["candidates"]}
    assert sec_by_label["积分明细查询"]["status"] == "approved"
    assert sec_by_label["扫码下单（支持优惠券）"]["status"] == "pending_review"
    assert sec_by_label["退款申请"]["status"] == "pending_review"

    reqs_after = client.get(f"/api/v1/projects/{project_id}/requirements").json()
    assert {r["name"] for r in reqs_after} == {"扫码下单", "退款申请", "积分明细查询"}


def test_closure_review_model_cleans_and_persists_suggested_answers(client, monkeypatch):
    """closure_review_model 对 suggested_answers 去空、去重、限 4 条、截断 140 字并透传落库。"""
    project = _create_project(client, "P-CLOSURE-SUGGEST")
    project_id = project["id"]
    req_resp = client.post(
        f"/api/v1/projects/{project_id}/requirements",
        json={
            "origin": "greenfield",
            "name": "订单退款闭环",
            "custom_module_path": "订单 / 售后",
            "description": "客户发起退款后由财务复核退回。",
            "priority": "P0",
            "role": "客服",
            "terminal": "admin",
            "acceptance_overrides": [
                {
                    "scenario": "全额退款",
                    "given": "已支付",
                    "when": "提交退款",
                    "then": "审核后退回",
                    "category": "main",
                }
            ],
            "estimate": {"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1},
        },
    )
    assert req_resp.status_code == 200, req_resp.text
    req_id = req_resp.json()["id"]

    long_answer = "超长建议" + ("甲" * 200)
    assert len(long_answer) == 204

    cleaned = closure_review_model.validate_result(
        {
            "ok": True,
            "model": "mock/closure",
            "data": {
                "verdict": "gaps",
                "summary": "发现退款审核缺口。",
                "issues": [
                    {
                        "title": "缺少退款超时规则",
                        "dimension": "异常与退回",
                        "severity": "clarify",
                        "requirement_ids": [req_id],
                        "evidence": "未说明超时未审处理方式。",
                        "suggestion": "明确超时自动通过或升级提醒。",
                        "suggested_answers": [
                            "  超过 24 小时未审自动提醒店长  ",
                            "",
                            "超过 24 小时未审自动提醒店长",
                            12345,
                            long_answer,
                            "超过 48 小时未审自动通过",
                        ],
                    },
                    {
                        "title": "无建议答复字段的兼容项",
                        "dimension": "前置数据与规则",
                        "severity": "suggestion",
                        "requirement_ids": [req_id],
                        "evidence": "缺少说明。",
                        "suggestion": "补充说明。",
                        "suggested_answers": ["补齐字段口径说明", "明确必填与校验规则"],
                    },
                ],
            },
        },
        {"requirements": [{"id": req_id}], "confirmation_questions": []},
    )
    first_answers = cleaned["issues"][0]["suggested_answers"]
    assert len(first_answers) == 3
    assert first_answers[0] == "超过 24 小时未审自动提醒店长"
    assert len(first_answers[1]) == 140
    assert first_answers[2] == "超过 48 小时未审自动通过"
    assert cleaned["issues"][1]["suggested_answers"] == ["补齐字段口径说明", "明确必填与校验规则"]

    monkeypatch.setattr(
        closure_review_service,
        "_invoke_agent",
        lambda _payload: {
            "ok": True,
            "model": "mock/closure",
            "data": {
                "verdict": "gaps",
                "summary": "发现退款审核缺口。",
                "issues": [
                    {
                        "title": "缺少退款超时规则",
                        "dimension": "异常与退回",
                        "severity": "clarify",
                        "requirement_ids": [req_id],
                        "evidence": "未说明超时未审处理方式。",
                        "suggestion": "明确超时自动通过或升级提醒。",
                        "suggested_answers": ["24小时超时自动升级", "不支持超时自动通过"],
                    }
                ],
            },
        },
    )
    post_resp = client.post(f"/api/v1/projects/{project_id}/closure-review", json={})
    assert post_resp.status_code == 200, post_resp.text
    assert post_resp.json()["review"]["issues"][0]["suggested_answers"] == [
        "24小时超时自动升级",
        "不支持超时自动通过",
    ]

    get_resp = client.get(f"/api/v1/projects/{project_id}/closure-review")
    assert get_resp.status_code == 200, get_resp.text
    assert get_resp.json()["review"]["issues"][0]["suggested_answers"] == [
        "24小时超时自动升级",
        "不支持超时自动通过",
    ]
