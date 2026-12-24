"""AI 一句话起草规则/流程 + AI 就地微调候选的契约测试。

覆盖的契约（每条断言都对应一句可被违反的行为承诺）：
- draft_rule / draft_process 是确定性纯函数，输出必须能通过 RuleCreate / ProcessCreate 校验，
  也就是「AI 起草的草案可以直接被创建端点接受」。
- POST /rules/ai-draft、POST /processes/ai-draft 是零副作用起草：不落库。
- POST /candidates/{id}/ai-tweak 按自然语言指令改草案并重算 ROI，且只对待审项开放。
- 三个端点都必须登录；跨租户资源不可见（404）；入参非法（422）。
"""

from app.core.db import engine
from app.main import app
from app.models import AuditEvent, CandidateRequirement, Tenant
from app.schemas.process import ProcessCreate
from app.schemas.rule import RuleCreate
from app.services import ai_draft_service
from app.services.candidate_service import apply_tweak_instruction
from fastapi.testclient import TestClient
from sqlmodel import Session, select

RULES = "/api/v1/rules"
PROCESSES = "/api/v1/processes"
CANDIDATES = "/api/v1/candidates"

RULE_PROMPT = "折扣率 70%，超时 3 天未处理自动升级"
PROCESS_PROMPT = "客户提交申请，然后主管审批，最后财务复核，48 小时内完成"


# 60 小时工时基线：8 + 4 + 16 + 24 + 8
def _base_draft() -> dict:
    """每次返回全新草案，避免用例之间共享可变状态。"""
    return {
        "code": "STD-AI-001",
        "name": "冷链入库温控验收",
        "module_path": "冷链仓储/入库验收",
        "estimate": {
            "product": 8,
            "design": 4,
            "frontend": 16,
            "backend": 24,
            "test": 8,
        },
        "acceptance": ["场景A", "场景B", "场景C"],
        "items": [{"name": "功能1"}, {"name": "功能2"}, {"name": "功能3"}],
        "promotion_type": "standard_feature",
    }


def seed_candidate(*, review_status="pending", other_tenant=False, draft=None) -> str:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        if other_tenant:
            tenant = Tenant(code="other", name="Other")
            session.add(tenant)
            session.flush()
        row = CandidateRequirement(
            tenant_id=tenant.id,
            raw_text="候审文本",
            review_status=review_status,
            draft=draft if draft is not None else {},
        )
        session.add(row)
        session.commit()
        return row.id


# ── 规则起草 ─────────────────────────────────────────────────────────────────


def test_draft_rule_is_deterministic_and_schema_valid():
    """同一句话起草两次结果一致，且草案必然满足 RuleCreate 约束。"""
    first = ai_draft_service.draft_rule(RULE_PROMPT)
    second = ai_draft_service.draft_rule(RULE_PROMPT)
    assert first == second
    assert first["source"] == "deterministic"
    assert first["rule_type"] == "calculation"
    assert first["scope"] == "universal"

    payload = {key: value for key, value in first.items() if key != "source"}
    validated = RuleCreate(**payload)
    assert validated.code == first["code"]
    assert validated.default_params == {"rate_pct": 70, "days": 3}
    assert validated.parameter_schema["properties"]["rate_pct"]["minimum"] == 0
    assert validated.parameter_schema["properties"]["days"]["type"] == "number"


def test_ai_draft_rule_endpoint_returns_draft_without_persisting(client):
    """端点返回可直接创建的草案，且起草本身不落库。"""
    response = client.post(f"{RULES}/ai-draft", json={"prompt": RULE_PROMPT})
    assert response.status_code == 200, response.text
    draft = response.json()
    assert draft["source"] == "deterministic"
    assert draft["default_params"] == {"rate_pct": 70, "days": 3}
    assert draft["parameter_schema"]["properties"]["rate_pct"]["title"] == "百分比"

    listed = client.get(RULES).json()
    assert all(item["code"] != draft["code"] for item in listed)

    payload = {key: value for key, value in draft.items() if key != "source"}
    created = client.post(RULES, json=payload)
    assert created.status_code == 200, created.text
    assert created.json()["code"] == draft["code"]


def test_ai_draft_rule_requires_login():
    """未登录调用起草端点 → 401，不返回任何草案。"""
    with TestClient(app) as anonymous:
        response = anonymous.post(f"{RULES}/ai-draft", json={"prompt": RULE_PROMPT})
    assert response.status_code == 401


def test_ai_draft_rule_rejects_invalid_prompt(client):
    """空提示词 422；只有空白的提示词 400 且给出明确错误码。"""
    blank = client.post(f"{RULES}/ai-draft", json={"prompt": ""})
    assert blank.status_code == 422

    whitespace = client.post(f"{RULES}/ai-draft", json={"prompt": "   "})
    assert whitespace.status_code == 400
    assert whitespace.json()["error"]["code"] == "PROMPT_REQUIRED"

    too_long = client.post(f"{RULES}/ai-draft", json={"prompt": "x" * 4001})
    assert too_long.status_code == 422


# ── 流程起草 ─────────────────────────────────────────────────────────────────


def test_draft_process_is_deterministic_and_schema_valid():
    """流程草案切步骤、判节点类型、识别角色、抽 SLA，且结果确定。"""
    first = ai_draft_service.draft_process(PROCESS_PROMPT)
    second = ai_draft_service.draft_process(PROCESS_PROMPT)
    assert first == second
    assert first["source"] == "deterministic"
    assert first["sla_policy"] == "48小时内完成"
    assert first["description"] == PROCESS_PROMPT

    payload = {key: value for key, value in first.items() if key != "source"}
    validated = ProcessCreate(**payload)
    assert [step.step_type for step in validated.steps] == [
        "requirement",
        "approval",
        "approval",
    ]
    assert [step.role for step in validated.steps] == ["客户", "主管", "财务"]
    assert [step.step_key for step in validated.steps] == ["STEP_1", "STEP_2", "STEP_3"]
    assert validated.steps[-1].next_step_key is None
    assert validated.steps[0].next_step_key == "STEP_2"


def test_ai_draft_process_endpoint_returns_draft_without_persisting(client):
    """流程端点返回可直接创建的草案，且起草本身不落库。"""
    response = client.post(f"{PROCESSES}/ai-draft", json={"prompt": PROCESS_PROMPT})
    assert response.status_code == 200, response.text
    draft = response.json()
    assert draft["source"] == "deterministic"
    assert len(draft["steps"]) == 3
    assert draft["sla_policy"] == "48小时内完成"
    assert draft["description"] == PROCESS_PROMPT

    listed = client.get(PROCESSES).json()
    assert all(item["code"] != draft["code"] for item in listed)

    payload = {key: value for key, value in draft.items() if key != "source"}
    created = client.post(PROCESSES, json=payload)
    assert created.status_code == 200, created.text
    assert created.json()["code"] == draft["code"]


def test_ai_draft_process_requires_login():
    """未登录调用流程起草端点 → 401。"""
    with TestClient(app) as anonymous:
        response = anonymous.post(f"{PROCESSES}/ai-draft", json={"prompt": PROCESS_PROMPT})
    assert response.status_code == 401


def test_ai_draft_process_rejects_invalid_prompt(client):
    """空提示词 422；只有空白的提示词 400。"""
    blank = client.post(f"{PROCESSES}/ai-draft", json={"prompt": ""})
    assert blank.status_code == 422

    whitespace = client.post(f"{PROCESSES}/ai-draft", json={"prompt": "   "})
    assert whitespace.status_code == 400
    assert whitespace.json()["error"]["code"] == "PROMPT_REQUIRED"


# ── 候选微调：指令解析 ───────────────────────────────────────────────────────


def test_tweak_instruction_parses_reuse_discount_rename_and_removal():
    """一句话指令同时改复用率、缩放工时、改名、删条目，并重算 ROI。"""
    draft, applied = apply_tweak_instruction(
        "复用率 70%，工时打八折，改名为冷链温控验收，删第 3 条",
        _base_draft(),
    )
    assert applied == [
        "reuse_factor=0.7",
        "hours_scale=0.8",
        "name=冷链温控验收",
        "removed_items[3]",
    ]
    assert draft["name"] == "冷链温控验收"
    assert draft["estimate"] == {
        "product": 6.4,
        "design": 3.2,
        "frontend": 12.8,
        "backend": 19.2,
        "test": 6.4,
    }
    assert draft["roi"] == {
        "original_hours": 48.0,
        "reuse_factor": 0.7,
        "reuse_hours": 33.6,
        "saved_hours": 14.4,
        "saved_days": 1.8,
        "efficiency_pct": 30.0,
    }
    assert draft["last_tweak"]["instruction"].startswith("复用率 70%")
    assert [item["name"] for item in draft["items"]] == ["功能1", "功能2"]
    assert draft["acceptance"] == ["场景A", "场景B", "场景C"]


def test_tweak_instruction_falls_back_to_acceptance_when_no_items():
    """草案没有 items 时，删条作用在验收标准上。"""
    draft = _base_draft()
    draft.pop("items")
    next_draft, applied = apply_tweak_instruction("删第 3 条", draft)
    assert applied == ["removed_acceptance[3]"]
    assert next_draft["acceptance"] == ["场景A", "场景B"]


def test_tweak_instruction_accepts_chinese_numeral_and_legacy_wording():
    """「工时打八折」「删第三条」「复用系数 70%」与数字写法等价。"""
    chinese, _ = apply_tweak_instruction("工时打八折，删第三条，复用系数 70%", _base_draft())
    arabic, _ = apply_tweak_instruction("工时打8折，删第3条，复用系数 70%", _base_draft())
    assert chinese["estimate"] == arabic["estimate"]
    assert chinese["roi"] == arabic["roi"]
    assert chinese["roi"]["reuse_factor"] == 0.7


def test_tweak_instruction_keeps_unrelated_fields_untouched():
    """指令没提到的字段不得被改动，ROI 必须随复用率重算。"""
    base = _base_draft()
    draft, applied = apply_tweak_instruction("复用率 70%", base)
    assert applied == ["reuse_factor=0.7"]
    assert draft["code"] == base["code"]
    assert draft["estimate"] == base["estimate"]
    assert draft["acceptance"] == base["acceptance"]
    assert draft["roi"]["original_hours"] == 60.0
    assert draft["roi"]["reuse_factor"] == 0.7
    assert draft["roi"]["saved_hours"] == 18.0


# ── 候选微调：端点 ───────────────────────────────────────────────────────────


def test_ai_tweak_updates_draft_and_recomputes_roi(client):
    """端点就地改草案、重算 ROI 并留痕。"""
    candidate_id = seed_candidate(draft=_base_draft())
    response = client.post(
        f"{CANDIDATES}/{candidate_id}/ai-tweak",
        json={"instruction": "复用率 70%"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["roi"]["reuse_factor"] == 0.7
    assert body["roi"]["original_hours"] == 60.0
    assert body["draft"]["roi"]["reuse_factor"] == 0.7
    assert body["draft"]["last_tweak"]["instruction"] == "复用率 70%"
    assert body["draft"]["last_tweak"]["applied"] == ["reuse_factor=0.7"]

    with Session(engine) as session:
        row = session.get(CandidateRequirement, candidate_id)
        assert row is not None
        assert row.review_status == "pending"
        assert row.draft["roi"]["reuse_factor"] == 0.7
        events = session.exec(select(AuditEvent).where(AuditEvent.object_id == candidate_id)).all()
        assert [event.action for event in events] == ["ai_tweaked"]


def test_ai_tweak_scales_estimate_and_renames(client):
    """「工时打八折 + 改名」在端点上同样生效。"""
    candidate_id = seed_candidate(draft=_base_draft())
    response = client.post(
        f"{CANDIDATES}/{candidate_id}/ai-tweak",
        json={"instruction": "工时打八折，改名为冷链温控验收"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["draft"]["name"] == "冷链温控验收"
    assert body["draft"]["estimate"]["backend"] == 19.2
    assert body["roi"]["original_hours"] == 48.0


def test_ai_tweak_rejects_settled_candidate(client):
    """已裁决（终态）的候选不允许再微调 → 409。"""
    candidate_id = seed_candidate(review_status="accepted", draft=_base_draft())
    response = client.post(
        f"{CANDIDATES}/{candidate_id}/ai-tweak",
        json={"instruction": "复用率 70%"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CANDIDATE_NOT_PENDING"


def test_ai_tweak_hides_other_tenant_candidate(client):
    """跨租户候选不可见 → 404。"""
    candidate_id = seed_candidate(other_tenant=True, draft=_base_draft())
    response = client.post(
        f"{CANDIDATES}/{candidate_id}/ai-tweak",
        json={"instruction": "复用率 70%"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_ai_tweak_requires_login():
    """未登录调用微调端点 → 401。"""
    with TestClient(app) as anonymous:
        response = anonymous.post(
            f"{CANDIDATES}/whatever/ai-tweak",
            json={"instruction": "复用率 70%"},
        )
    assert response.status_code == 401


def test_ai_tweak_rejects_blank_instruction(client):
    """空指令 422（请求体校验层拦截）。"""
    candidate_id = seed_candidate(draft=_base_draft())
    response = client.post(
        f"{CANDIDATES}/{candidate_id}/ai-tweak",
        json={"instruction": ""},
    )
    assert response.status_code == 422
