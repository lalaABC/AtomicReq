"""通过工作台服务验证两个受众的 Markdown，测试过程只提供内存项目。"""

import re
from contextlib import contextmanager
from copy import deepcopy
from io import BytesIO
from unittest.mock import Mock, patch

import pytest
from app.core.actor import Actor
from app.models import DocumentVersion
from app.services import ai_document_versions as versions
from app.services import ai_document_writer as writer
from app.services import project_service
from app.services.ai_requirement_document_source import build_document_payload
from app.services.common import canonical_hash, canonical_json
from app.services.project_document import assembly as document_assembly
from app.services.project_document import build_export_context
from app.services.project_export_service import export_project_scope, preview_project_scope
from docx import Document
from docx.shared import Cm
from fastapi import HTTPException
from sqlmodel import Session

from test_ai_document_writer import _result

ACTOR = Actor(user_id="u", tenant_id="t", role="pm", permissions=frozenset({"scope.edit"}))
HEADERS = ["编号", "名称", "需求描述", "业务规则", "异常与验收"]
ESTIMATE = {"product": 1, "design": 0, "frontend": 2, "backend": 3, "test": 1}


def _project():
    return {
        "id": "p1",
        "revision": 3,
        "code": "P-01",
        "name": "资料归档",
        "owner_name": "项目负责人",
        "tech_stack": ["开发约束"],
        "initial_brief": "最初的口述背景",
        "total_hours": 21,
        "requirements": [
            {
                "id": "a",
                "code": "A-01",
                "name": "导出目录",
                "module_path": "乙域/目录",
                "role": "办理人",
                "terminal": "网页端",
                "origin": "variant",
                "atom_code": "ATOM-DOC-01",
                "description": "选择目录 | 文档\n保留 <顺序>",
                "project_rules": [
                    {
                        "kind": "agent_assembly_confirmation",
                        "original_text": "临时口述材料",
                        "permissions": ["file:export"],
                        "fields": ["目录名称"],
                        "constraints": ["仅导出所选目录", "归档批次待客户确认"],
                    }
                ],
                "atom_version": {
                    "statement": "标准文档导出",
                    "acceptance": [{"scenario": "本项已替换", "then": "旧结果"}],
                    "content": {"inputs": ["目录编号"], "outputs": ["目录清单"]},
                },
                "acceptance_overrides": [
                    {
                        "seq": 9,
                        "scenario": "导出空目录",
                        "given": "源目录为空",
                        "when": "执行导出",
                        "then": "提示无文件",
                        "category": "exception",
                    },
                    {
                        "seq": 10,
                        "scenario": "打开清单",
                        "then": "两秒内显示",
                        "category": "performance",
                    },
                ],
                "priority": "P0",
                "estimate": ESTIMATE,
            },
            {
                "id": "b",
                "code": "B-01",
                "name": "归档",
                "custom_module_path": "甲域/资料",
                "origin": "greenfield",
                "priority": "P1",
                "estimate": ESTIMATE,
            },
            {
                "id": "c",
                "code": "A-02",
                "name": "按资料的最后修改日期和目录顺序排列",
                "module_path": "乙域/目录",
                "priority": "P2",
                "estimate": ESTIMATE,
                "atom_version": {
                    "statement": "可以按时间排序",
                    "acceptance": [{"scenario": "最近更新", "then": "先显示最近更新的文件"}],
                },
            },
            {
                "code": "D-01",
                "name": "删除目录",
                "status": "excluded",
                "estimate": {"backend": 99},
                "acceptance_overrides": ["不在范围的验收"],
            },
        ],
    }


def _source(data):
    original = deepcopy(data)
    session = Mock(spec=Session)
    with (
        patch.object(project_service, "get_project", return_value=data),
        patch.object(
            document_assembly,
            "confirmation_questions",
            return_value=[
                {
                    "question": "是否合并归档",
                    "answer": "分开整理",
                    "run_id": "run",
                    "index": 1,
                    "required": True,
                },
            ],
        ) as live,
        patch.object(
            document_assembly,
            "confirmation_state",
            return_value={
                "questions": [{"question": "锁版时保留的问题"}],
                "confirmation_evidence": "recorded",
            },
        ) as frozen,
    ):
        ctx = build_export_context(session, ACTOR, "p1", "internal")
        assert live.called != bool(data.get("revision_locked"))
        assert frozen.called == bool(data.get("revision_locked"))
        assert original == data
        assert not session.mock_calls
        return versions.Source(
            ctx, None, {a: build_document_payload(ctx, None, a) for a in versions.AUDIENCES}
        )


def _project_source():
    data = _project()
    data["requirements"][0]["description"] = "选择目录 | 文档\n保留原有顺序"
    entry = data["requirements"][1]
    entry.update(
        name="查询资料",
        description="按编号查询已归档文件",
        role="办理人",
        terminal="网页端",
        acceptance_overrides=[{"scenario": "最近更新", "then": "先显示最近更新的文件"}],
    )
    data["requirements"].pop(2)
    data.update(total_hours=14)
    return _source(data)


def _stored(source, audience, phase="draft"):
    payload = source.payloads[audience]
    with patch.object(writer, "_invoke_document_agent", side_effect=_result) as invoke:
        doc = writer.write_document(payload, phase)
    invoke.assert_called_once()
    rendered = {
        "document": doc,
        "schema": versions.SCHEMA,
        "phase": phase,
        "source_hash": source.fingerprint,
        "audience": audience,
    }
    return DocumentVersion(
        tenant_id="t",
        manifest_id="m",
        content_version="1",
        status=phase,
        content_hash=canonical_hash(rendered),
        rendered=rendered,
        markdown=doc["copy_text"],
    )


@contextmanager
def _existing(source, *documents):
    session = Mock(spec=Session)
    rows = [
        dict(
            id=doc.id,
            created_at=doc.created_at.isoformat(),
            phase=doc.status,
            status=doc.status,
            source_hash=doc.rendered["source_hash"],
        )
        for doc in documents
    ]
    session.get.side_effect = lambda model, key: next(
        (doc for doc in documents if doc.id == key), None
    )
    with (
        patch.object(versions, "current_source", return_value=source),
        patch.object(versions, "history", return_value=rows),
        patch.object(
            writer, "_invoke_document_agent", side_effect=AssertionError("读取时不可调用模型")
        ) as invoke,
    ):
        yield session
        invoke.assert_not_called()
        session.commit.assert_not_called()
        session.add.assert_not_called()


def _section(doc, key):
    return next(s["blocks"] for s in doc["sections"] if s["id"] == key)


@pytest.mark.parametrize("audience", ["customer", "internal"])
def test_preview_markdown_grouping_escaping_and_traceability(audience):
    source = _project_source()
    archived = _stored(source, audience)
    with _existing(source, archived) as session:
        preview = preview_project_scope(session, ACTOR, "p1", audience=audience)
        payload, media, filename = export_project_scope(
            session, ACTOR, "p1", fmt="md", audience=audience
        )
        raw, _, _ = export_project_scope(session, ACTOR, "p1", fmt="docx", audience=audience)
    assert preview["generation"]["status"] == "ready"
    assert preview["generation"]["version_id"] == archived.id
    assert media == "text/markdown; charset=utf-8" and filename.endswith(".md")
    doc = preview["views"]["document"]
    md = doc["copy_text"]
    assert payload.decode() == md == archived.markdown
    assert "model" not in doc and "source_hash" not in doc
    assert re.findall(r"^## (.+)$", md, re.M) == [
        "1 引言",
        "2 总体描述",
        "3 角色与对象",
        "4 功能需求",
        "5 非功能需求",
        "6 数据与接口",
        "7 验收标准",
        "8 需求追踪",
        "9 分期实施",
        "附录",
    ]
    assert "版本修订记录" in md and "1.5 需求表述约定" not in md and "P0" not in md
    assert "客户交付版 ·" not in doc["subtitle"] and "内部评审版 ·" not in doc["subtitle"]
    assert r"选择目录 \| 文档 保留原有顺序" in md
    assert "旧结果" not in md and "先显示最近更新的文件" in md
    assert "不在范围的验收" not in md and "删除目录" in md.split("## 9 分期实施")[1]
    assert "99.00" not in md
    assert ("14.00 ÷ 8 ≈ 1.75" in md) == (audience == "internal")
    assert ("1.75 人天" in md) == (audience == "internal")
    assert ("源目录为空" in md) == (audience == "internal")
    assert ("五岗位工时明细" in md) == (audience == "internal")
    assert ("分开整理" in md) == (audience == "internal")
    assert len(md.split("## 4 功能需求")[1].split("## 5 非功能需求")[0]) * 2 > len(md)
    tables = [b for b in _section(doc, "scope") if b.get("headers") == HEADERS]
    assert len(tables) == 2
    rows = [r for table in tables for r in table["rows"]]
    assert all(len(r) == 5 and 1 <= len(r[1]) <= 24 and all(r) for r in rows)
    if audience == "internal":
        assert [r[0] for r in rows] == ["FR-01-01", "FR-02-01"]
        cases = next(b["items"] for b in _section(doc, "acceptance") if b["type"] == "bullets")
        matrix = next(b["rows"] for b in _section(doc, "appendix") if b["type"] == "table")
        forward = {code: ids.split("、") for code, ids in matrix}
        reverse = {line.split("　")[0]: line.split("　")[1].split("、") for line in cases}
        assert set(forward) == {"FR-01-01", "FR-02-01", "NFR-PER-01"}
        assert len(cases) == len(reverse) == 3
        assert {(code, ac) for code, ids in forward.items() for ac in ids} == {
            (code, ac) for ac, ids in reverse.items() for code in ids
        }
        tbd = set(re.findall(r"TBD-\d+", md.split("## 8 需求追踪")[1].split("## 9 分期实施")[0]))
        assert tbd == set(re.findall(r"TBD-\d+", md.split("## 8 需求追踪")[0]))
    else:
        assert [r[0] for r in rows] == ["需求 1.1", "需求 2.1"]
        acc_table = next(b["rows"] for b in _section(doc, "acceptance") if b["type"] == "table")
        assert len(acc_table) == 3 and acc_table[0][0] == "验收 01"
        assert "FR-01-01" not in md and "AC-01" not in md and "追踪矩阵" not in md
        assert "异常时如何处理" not in md and "总工时 T = Σ" not in md
    word = Document(BytesIO(raw))
    assert archived.rendered["document"]["title"] == word.paragraphs[0].text
    assert len(word.tables) >= 2 and all(
        sum(col.width or 0 for col in t.columns) <= Cm(15.4) for t in word.tables
    )


def test_visibility_and_review_state():
    data = _project()
    source = _source(data)
    internal = canonical_json(source.payloads["internal"])
    customer = canonical_json(source.payloads["customer"])
    for term in ("临时口述材料", "最初的口述背景"):
        assert term not in internal + customer
    for term in (
        "开发约束",
        "file:export",
        "执行导出",
        "源目录为空",
        "分开整理",
        "归档批次待客户确认",
    ):
        assert term in internal and term not in customer
    assert "仅导出所选目录" in customer and "提示无文件" in customer
    assert "标准文档导出" not in customer and "标准文档导出" in internal
    data["requirements"].reverse()
    assert source.fingerprint == _source(data).fingerprint
    data.update(revision_locked=True, approved_hash="1" * 64)
    locked = _source(data)
    assert "锁版时保留的问题" in canonical_json(locked.payloads["internal"])
    assert "分开整理" not in canonical_json(locked.payloads)
    assert locked.fingerprint != source.fingerprint


@pytest.mark.parametrize("empty_scope", [True, False])
def test_empty_preview_does_not_build_a_document_or_start_ai(empty_scope):
    data = _project()
    if empty_scope:
        data.update(requirements=[], total_hours=0)
    source = _source(data)
    with _existing(source) as session:
        preview = preview_project_scope(session, ACTOR, "p1")
        assert preview["views"]["document"] is None
        assert preview["generation"]["status"] == "empty"
        assert preview["generation"]["can_generate"] != empty_scope
        for fmt in ("md", "docx"):
            with pytest.raises(HTTPException) as error:
                export_project_scope(session, ACTOR, "p1", fmt=fmt)
            assert error.value.status_code == 409
        session.get.assert_not_called()


def test_history_is_read_only_and_stale_version_cannot_be_delivered():
    source = _project_source()
    previous = _stored(source, "customer")
    changed = deepcopy(source)
    changed.payloads["customer"]["sourceHash"] = "变更后的范围"
    with _existing(changed, previous) as session:
        stale = preview_project_scope(session, ACTOR, "p1")
        assert stale["generation"]["status"] == "stale"
        with pytest.raises(HTTPException) as error:
            export_project_scope(session, ACTOR, "p1", fmt="md")
        assert error.value.status_code == 409
    current = _stored(changed, "customer", phase="final")
    with _existing(changed, current, previous) as session:
        historical = preview_project_scope(session, ACTOR, "p1", version_id=previous.id)
        assert historical["views"]["document"]["copy_text"] == previous.markdown
        assert (
            not historical["generation"]["can_generate"]
            and not historical["generation"]["can_finalize"]
        )
        latest = preview_project_scope(session, ACTOR, "p1")
        assert latest["views"]["document"]["copy_text"] == current.markdown
        assert previous.markdown != current.markdown
        with pytest.raises(HTTPException) as error:
            preview_project_scope(session, ACTOR, "p1", version_id="其他项目版本")
        assert error.value.status_code == 404


def test_modified_markdown_is_not_served_or_rewritten():
    source = _project_source()
    row = _stored(source, "internal")
    row.markdown = "已被外部更改"
    with _existing(source, row) as session, pytest.raises(HTTPException) as error:
        preview_project_scope(session, ACTOR, "p1", audience="internal")
    assert "DOCUMENT_HASH_INVALID" in str(error.value.detail)


def test_customer_uses_final_public_terms_only():
    data = _project()
    row = data["requirements"][0]
    row["project_rules"] = [
        "已替换的约定",
        {"name": "未对外的条款", "visibility": "internal"},
        {
            "kind": "agent_assembly_confirmation",
            "fields": [{"label": "仅供评审使用", "visibility": "internal"}, "目录编号"],
            "constraints": [
                {"key": "file", "description": "可以重名", "status": "confirmed"},
                {"key": "file", "description": "拒绝重名", "status": "final"},
            ],
        },
    ]
    row["process_refs"] = [{"name": "不公开的流程", "visibility": "internal"}]
    row["acceptance_overrides"] = [
        {"scenario": "仅供测试", "then": "测试用例结果", "visibility": "internal"}
    ]
    data.update(requirements=[row], total_hours=7)
    customer = canonical_json(_source(data).payloads["customer"])
    assert "拒绝重名" in customer
    for term in (
        "已替换的约定",
        "可以重名",
        "仅供评审使用",
        "未对外的条款",
        "不公开的流程",
        "仅供测试",
        "测试用例结果",
    ):
        assert term not in customer
    assert "测试用例结果" in canonical_json(_source(data).payloads["internal"])


@pytest.mark.parametrize("audience", ["customer", "internal"])
def test_plain_text_criteria_and_parenthesized_roles(audience):
    data = _project()
    row = data["requirements"][0]
    row.update(
        role="访客（招聘方/合作方）、管理员",
        terminal="浏览器（手机端、电脑端）",
        acceptance_overrides=[
            "头像加载失败时显示默认占位图",
            {"seq": 2, "scenario": "页面在不同宽度下均无横向滚动", "then": None},
            {"seq": 3, "scenario": "切换目录", "when": "点击目录"},
        ],
    )
    data.update(requirements=[row], total_hours=7)
    payload = _source(data).payloads[audience]
    feature = payload["requirements"][0]
    assert feature["roles"] == ["访客（招聘方/合作方）", "管理员"]
    assert feature["terminals"] == ["浏览器（手机端、电脑端）"]
    cases = payload["acceptance"]
    assert cases[0]["result"] == "头像加载失败时显示默认占位图"
    assert cases[1]["result"] == "页面在不同宽度下均无横向滚动"
    assert not cases[2]["result"] and feature["pending_id"]
    assert "异常时如何处理" not in canonical_json(payload["pending"])


def test_plain_text_does_not_promote_placeholder_or_action_to_result():
    data = _project()
    row = data["requirements"][0]
    row.update(acceptance_overrides=["待确认", "点击提交，打开目录", "随意", "验收场景"])
    data.update(requirements=[row], total_hours=7)
    for audience in ("customer", "internal"):
        payload = _source(data).payloads[audience]
        cases = payload["acceptance"]
        assert len(cases) == 4 and all(not c["result"] for c in cases)
        assert payload["requirements"][0]["pending_id"] in payload["ids"]["tbd"]


def test_customer_does_not_receive_change_note_as_acceptance():
    data = _project()
    row = data["requirements"][0]
    row.update(acceptance_overrides=["请删掉这一条", "点击目录", "目录为空时显示提示"])
    data.update(requirements=[row], total_hours=7)
    customer = canonical_json(_source(data).payloads["customer"])
    internal = canonical_json(_source(data).payloads["internal"])
    assert "请删掉这一条" not in customer and "点击目录" not in customer
    assert "请删掉这一条" in internal and "点击目录" in internal
    assert "目录为空时显示提示" in customer and "TBD-" in customer
