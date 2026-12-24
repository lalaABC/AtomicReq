"""文档写作依据只用内存对象和临时原型文件，不访问任何数据库或模型。"""

from copy import deepcopy
from datetime import UTC, datetime
from unittest.mock import Mock, patch

import pytest
from app.core.actor import Actor
from app.models import ProjectMemory, Prototype, PrototypeAnnotation
from app.prototype.core import project_config
from app.services import prototype_service
from app.services.ai_requirement_document_memory import confirmed_project_memories
from app.services.ai_requirement_document_source import (
    build_document_payload,
    has_generation_in_progress,
    latest_ready_prototype,
)
from app.services.common import canonical_json
from app.services.project_document.assembly import _build_item, build_context_from_items
from fastapi import HTTPException
from sqlmodel import Session

ACTOR = Actor(user_id="user", tenant_id="tenant", role="pm")
PROJECT = "prj_doc"
HOURS = {"product": 1, "design": 0, "frontend": 1, "backend": 4, "test": 1}


def _ctx():
    source = {
        "code": "ASM-38",
        "name": "提交资料",
        "role": "经办人",
        "module_path": "资料管理/提交",
        "priority": "P0",
        "estimate": HOURS,
        "atom_code": "ATM-42",
        "semver": "1.1.0",
    }
    standard = {
        "statement": "经办人提交所选资料",
        "acceptance": [{"scenario": "选中资料", "then": "显示提交时间"}],
    }
    custom = {
        **source,
        "code": "ASM-39",
        "origin": "variant",
        "name": "批量提交",
        "priority": "",
        "description": "可一次提交多个文件",
        "project_rules": [
            {
                "kind": "agent_assembly_confirmation",
                "original_text": "本周需要给张经理看初稿",
                "permissions": ["internal:submit"],
                "fields": ["资料名称"],
                "constraints": ["资料名称必填"],
            },
            {"name": "格式校验", "statement": "文件需有扩展名"},
        ],
        "acceptance_overrides": [
            {
                "given": "已登录",
                "when": "点击按钮",
                "then": "两秒内显示结果",
                "category": "performance",
            },
            {"scenario": "这条写错了请删除"},
        ],
    }
    excluded = {**source, "code": "ASM-40", "name": "删除资料", "status": "excluded"}
    items = [
        _build_item(None, "tenant", row, standard, allow_asset_lookup=False)
        for row in (custom, excluded, source)
    ]
    ctx = build_context_from_items(
        {
            "id": PROJECT,
            "name": "资料管理",
            "code": "PRJ-22",
            "revision": 2,
            "tech_stack": ["开发栈"],
            "total_hours": 14,
        },
        items,
        "internal",
        [
            {"question": "如何归档", "answer": "按年度归档"},
            {"question": "保存多久？", "answer": "保存两年", "visibility": "customer"},
        ],
    )
    ctx["memories"] = [
        {"category": "decision", "content": "分批交付的商务约定"},
        {
            "category": "decision",
            "content": "未获确认的条款",
            "status": "pending",
            "visibility": "public",
        },
        {"category": "exclusion", "content": "不提供传真，原因需保密", "excluded_name": "传真"},
    ]
    return ctx


def test_audiences_share_coverage_and_separate_project_facts():
    ctx = _ctx()
    original = deepcopy(ctx)
    customer = build_document_payload(ctx, None, "customer")
    internal = build_document_payload(ctx, None, "internal")
    assert ctx == original
    assert customer["prototype"] == {}
    assert customer["hours"]["days"] == 1.75
    assert customer["excluded"] == [{"name": "删除资料", "scope": "经办人提交所选资料"}]
    assert customer["questions"] == [["保存多久", "保存两年"]]
    assert customer["memories"] == [{"category": "exclusion", "content": "传真"}]
    for key in ("fr", "ac", "nfr"):
        assert customer["ids"][key] == internal["ids"][key]
    assert customer["ids"]["ac"] == ["AC-01", "AC-02", "AC-03"]
    assert customer["nonFunctional"][0]["code"] == "NFR-PER-01"
    standard, custom = customer["requirements"]
    assert standard["is_standard"] and not custom["is_standard"]
    assert custom["acceptance_ids"] == ["AC-02", "AC-03"]
    assert custom["pending_id"] and "strength" not in custom
    assert custom["scope"] == "可一次提交多个文件" and not custom["standard_statement"]
    assert custom["rules"] == ["格式校验：文件需有扩展名"]
    assert custom["confirmed_constraints"] == ["资料名称必填"]
    assert internal["requirements"][1]["standard_statement"] == "经办人提交所选资料"
    assert internal["requirements"][1]["estimate"] == HOURS
    assert internal["requirements"][1]["custom_difference"] == custom["scope"]
    for phrase in (
        "已登录",
        "点击按钮",
        "PRJ-22",
        "ATM-42",
        "ASM-39",
        "开发栈",
        "按年度归档",
        "分批交付的商务约定",
        "原因需保密",
        "internal:submit",
        "这条写错了请删除",
    ):
        assert phrase in canonical_json(internal) and phrase not in canonical_json(customer)
    assert "张经理" not in canonical_json([internal, customer])
    assert "未获确认的条款" not in canonical_json([internal, customer])


def test_source_hash_ignores_retry_and_read_order_but_tracks_business_edits():
    ctx = _ctx()
    first = build_document_payload(ctx, None, "internal")
    ctx["project"]["generated_at"] = datetime.now(UTC).isoformat()
    ctx["included"].reverse()
    ctx["memories"].reverse()
    retry = build_document_payload(ctx, None, "internal", repair_feedback=["核对追踪矩阵"])
    assert first["sourceHash"] == retry["sourceHash"] and "repairFeedback" not in first
    for key in ("scope", "question", "memory", "hours", "variant"):
        changed = deepcopy(ctx)
        if key == "scope":
            changed["included"][0]["description"] = "按月提交"
        if key == "question":
            changed["questions"][0]["answer"] = "按月份归档"
        if key == "memory":
            changed["memories"][0]["content"] = "不提供扫描"
        if key == "hours":
            changed["total_hours"] += 1
        if key == "variant":
            changed["included"][0]["variant_config"] = {"columns": ["提交时间"]}
        assert (
            first["sourceHash"] != build_document_payload(changed, None, "internal")["sourceHash"]
        )


def test_memory_query_limits_project_status_and_omits_private_reason():
    row = ProjectMemory(
        tenant_id=ACTOR.tenant_id,
        project_id=PROJECT,
        category="exclusion",
        source="candidate_reject",
        status="active",
        content="不提供邮寄，原因需保密",
        source_ref={"candidate_name": "邮寄"},
    )
    session = Mock(spec=Session)
    session.exec.return_value.all.return_value = [row]
    terms = confirmed_project_memories(session, ACTOR, PROJECT)
    stmt = session.exec.call_args.args[0]
    params = stmt.compile().params
    assert {v for v in params.values() if isinstance(v, str)} >= {
        "active",
        ACTOR.tenant_id,
        PROJECT,
    }
    ctx = {**_ctx(), "memories": terms}
    assert build_document_payload(ctx, None, "customer")["memories"] == [
        {"category": "exclusion", "content": "邮寄"}
    ]


def _snapshot(tmp_path, prototype, notes):
    session = Mock(spec=Session)
    session.exec.side_effect = [
        Mock(first=lambda: prototype),
        Mock(all=lambda: notes),
    ]
    with patch.object(prototype_service, "dir_for", return_value=tmp_path):
        return latest_ready_prototype(session, ACTOR, PROJECT)


def test_no_published_prototype_does_not_read_files():
    session = Mock(spec=Session)
    session.exec.return_value.first.return_value = None
    assert latest_ready_prototype(session, ACTOR, PROJECT) is None
    query = session.exec.call_args.args[0]
    sql = str(query)
    assert "prototype.updated_at" not in sql.split("ORDER BY")[-1]
    assert "prototype_run.finished_at" in sql
    assert ["ready", "generating"] in query.compile().params.values()
    assert has_generation_in_progress(session, ACTOR, PROJECT) is False
    session.exec.return_value.first.return_value = "prt_redraw"
    assert has_generation_in_progress(session, ACTOR, PROJECT)
    generating = session.exec.call_args.args[0].compile().params
    assert set(generating.values()) >= {ACTOR.tenant_id, PROJECT, "generating"}


def test_page_content_and_annotations_define_prototype_version(tmp_path):
    project_config.write_config_js(
        tmp_path, "资料中心", "1.0", [{"id": "M01", "title": "资料页", "path": "pages/form.html"}]
    )
    (tmp_path / "pages").mkdir()
    page = tmp_path / "pages/form.html"
    page.write_text(
        "<html><head><title>无关内容</title></head><body><script>后台代码</script>"
        "<style>模板样式</style><span hidden>隐藏段落</span><span>本周需要给张经理看初稿</span>"
        '<button>提  交</button><input placeholder="文件编号"><p>内部备注</p></body></html>',
        encoding="utf-8",
    )
    prototype = Prototype(
        tenant_id=ACTOR.tenant_id, project_id=PROJECT, name="资料", page_count=1, status="ready"
    )
    note = PrototypeAnnotation(
        tenant_id=ACTOR.tenant_id,
        prototype_id=prototype.id,
        page_id="M01",
        selector="#private",
        note="请联系小王确认",
        status="open",
    )
    first = _snapshot(tmp_path, prototype, [note])
    assert first and first["open_count"] == 1
    prototype.updated_at = datetime.now(UTC)
    prototype.locked_pages = ["M01"]
    prototype.status = "generating"
    assert _snapshot(tmp_path, prototype, [note]) == first
    ctx = _ctx()
    customer = build_document_payload(ctx, first, "customer")
    internal = build_document_payload(ctx, first, "internal")
    public = canonical_json(customer)
    for phrase in (
        "后台代码",
        "模板样式",
        "隐藏段落",
        "无关内容",
        "张经理",
        "内部备注",
        "请联系小王确认",
        "private",
        "<button>",
        prototype.id,
    ):
        assert phrase not in public
    assert "文件编号" in public and "提 交" in public
    assert customer["prototype"]["pending_id"] in customer["ids"]["tbd"]
    assert "请联系小王确认" in canonical_json(internal)
    assert "private" not in canonical_json(internal)
    note.status = "resolved"
    fixed = _snapshot(tmp_path, prototype, [note])
    assert fixed and first["fingerprint"] != fixed["fingerprint"] and not fixed["open_count"]
    page.write_text("<html><button>重新提交</button></html>", encoding="utf-8")
    updated = _snapshot(tmp_path, prototype, [note])
    assert updated and updated["fingerprint"] != fixed["fingerprint"]
    assert customer["sourceHash"] != build_document_payload(ctx, updated, "customer")["sourceHash"]


def test_missing_page_is_not_treated_as_a_backend_only_project(tmp_path):
    project_config.write_config_js(
        tmp_path, "资料中心", "1.0", [{"id": "M01", "title": "资料页", "path": "missing.html"}]
    )
    prototype = Prototype(
        tenant_id=ACTOR.tenant_id, project_id=PROJECT, name="资料", page_count=1, status="ready"
    )
    with pytest.raises(HTTPException) as failure:
        _snapshot(tmp_path, prototype, [])
    assert failure.value.status_code == 409
    assert "DOCUMENT_PROTOTYPE_INCOMPLETE" in str(failure.value.detail)


def test_only_confirmed_project_flows_with_public_steps_reach_the_document():
    ctx = _ctx()
    original = {
        "title": "资料流转",
        "steps": [
            {"label": "提交", "role": "经办人", "note": "不应出现"},
            {
                "label": "审核",
                "decisionLabel": "是否通过？",
                "exception_action": "退回补充",
                "permission": "file:edit",
            },
        ],
        "status": "confirmed",
        "related_requirement_codes": ["ASM-38", "ASM-40"],
        "note": "访谈原话",
        "assembly_run_id": "run_42",
    }
    ctx["flows"] = [
        original,
        {**original, "status": "draft", "title": "未确认流程"},
        {**original, "related_requirement_codes": ["ASM-40"], "title": "排除流程"},
        {**original, "steps": [{"label": "本周需要给张经理看初稿"}, {"label": "审核"}]},
    ]
    for audience in ("customer", "internal"):
        data = build_document_payload(ctx, None, audience)
        assert data["flows"] == [
            {
                "title": "资料流转",
                "steps": [
                    {"label": "提交", "role": "经办人"},
                    {"label": "审核", "decisionLabel": "是否通过", "exceptionAction": "退回补充"},
                ],
                "features": ["FR-01-01"],
            }
        ]
        assert "访谈原话" not in canonical_json(data)
    before = build_document_payload(ctx, None, "internal")
    original["steps"][0]["label"] = "补交"
    assert before["sourceHash"] != build_document_payload(ctx, None, "internal")["sourceHash"]


def test_customer_input_omits_project_identity_and_authentication_data():
    ctx = _ctx()
    row = ctx["items"][0]
    row["description"] = "客户邮箱 jane@example.com、手机 13800138000"
    ctx["project"]["name"] = "张三客户项目"
    ctx["project"]["customer_name"] = "张三"
    document = build_document_payload(ctx, None, "customer")
    serialized = canonical_json(document)
    assert "张三" not in serialized
    assert "jane@example.com" not in serialized
    assert "13800138000" not in serialized
    assert "客户邮箱" not in serialized
    assert document["project"]["name"] == "本项目"


def test_customer_keeps_clean_project_name_but_hides_customer_identity():
    ctx = _ctx()
    ctx["project"]["customer_name"] = "星辰科技有限公司"
    ctx["project"]["name"] = "智能仓储管理系统"
    clean = build_document_payload(ctx, None, "customer")
    assert clean["project"]["name"] == "智能仓储管理系统"
    assert "星辰" not in canonical_json(clean)

    ctx["project"]["name"] = "星辰仓储平台"
    leaked = build_document_payload(ctx, None, "customer")
    assert leaked["project"]["name"] == "本项目"
    assert "星辰" not in canonical_json(leaked)


@pytest.mark.parametrize("audience", ["internal", "customer"])
def test_both_audiences_redact_nested_contact_values_and_ignore_retry_hints(audience):
    ctx = _ctx()
    ctx["items"][0]["acceptance"][0]["then"] = "通知邮箱jane@example.com即可"
    ctx["items"][0]["business_rules"].append("业务主管 13800138000")
    ctx["questions"][0]["answer"] = "联系 jane@example.com"
    ctx["memories"].append(
        {"category": "decision", "content": "邮箱jane@example.com", "visibility": "public"}
    )
    proto = {
        "pages": [{"title": "资料页面", "visible_text": "上传资料\njane@example.com\n批量提交"}],
        "annotations": [{"page_id": "A01", "status": "open", "note": "13800138000 请核实"}],
        "open_count": 1,
    }
    original = build_document_payload(ctx, proto, audience)
    retry = build_document_payload(ctx, proto, audience, repair_feedback=["核实 jane@example.com"])
    assert original["sourceHash"] == retry["sourceHash"]
    assert "上传资料" in retry["prototype"]["pages"][0]["visible_text"]
    assert "jane@example.com" not in canonical_json(retry)
    assert "13800138000" not in canonical_json(retry)


@pytest.mark.parametrize("audience", ["internal", "customer"])
def test_business_credential_wording_survives_redaction_but_explicit_credentials_are_hidden(
    audience,
):
    ctx = _ctx()
    ctx["items"][0]["rules"].extend(
        [
            {
                "name": "账号规则",
                "statement": "支持账号密码登录和修改密码",
                "rule_type": "validation",
                "visibility": "customer",
            },
            {
                "name": "示例规则",
                "statement": "密码：Abcdefg",
                "rule_type": "validation",
                "visibility": "customer",
            },
            {
                "name": "令牌规则",
                "statement": "Token=secretvalue",
                "rule_type": "validation",
                "visibility": "customer",
            },
        ]
    )
    payload = build_document_payload(ctx, None, audience)
    text = canonical_json(payload)
    assert "支持账号密码登录和修改密码" in text
    assert "Abcdefg" not in text
    assert "secretvalue" not in text
