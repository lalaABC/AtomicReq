"""直接调用归档装配与 Markdown 生成器，不打开数据库。"""

from copy import deepcopy
from unittest.mock import Mock, patch

import pytest
from app.core.actor import Actor
from app.models import Atom, AtomVersion, ProjectRequirement
from app.models import TestCase as Case
from app.services import ai_document_archive as archive_service
from app.services import ai_document_writer as writer
from app.services.common import canonical_json
from app.services.doc_assembly import _assemble_sections, _live_section
from app.services.doc_service_render import render_markdown
from fastapi import HTTPException
from sqlmodel import Session

from test_ai_document_writer import _result

ACTOR = Actor(user_id="u", tenant_id="t", role="pm", permissions=frozenset({"scope.edit"}))


def _archive(sections):
    return {
        "template": {"key": "requirement_spec", "kind": "requirement_spec", "name": "需求规格书"},
        "project": {"id": "p1", "code": "P-01", "name": "资料管理"},
        "revision": 2,
        "generated_at": "2026-12-14T09:00:00+08:00",
        "sections": sections,
    }


def test_archive_draft_uses_shared_format_and_keeps_case_details():
    atom = Atom(tenant_id="t", code="AT-01", name="导出目录", module_path="资料管理/文件导出")
    version = AtomVersion(
        tenant_id="t", atom_id=atom.id, semver="1.0.0", statement="允许导出资料", content_hash="v1"
    )
    requirement = ProjectRequirement(
        tenant_id="t",
        project_id="p1",
        code="R-01",
        name=atom.name,
        description="按选中的文件夹导出资料",
        acceptance_overrides=[{"seq": 7, "scenario": "单选文件夹", "then": "只导出所选资料"}],
        process_refs=[{"name": "导出审批"}],
        estimate={"backend": 8},
    )
    case = Case(
        tenant_id="t",
        code="TC-01",
        title="核对文件名",
        preconditions="文件已归档",
        steps=["选中条目", "点击导出"],
        expected=["文件名与原件一致"],
        review_status="approved",
    )
    section = _live_section(requirement, version, atom, [{"scenario": "标准场景"}], [case])
    archive = _archive([section])
    session = Mock(spec=Session)
    with (
        patch.object(
            archive_service,
            "latest_ready_prototype",
            return_value={"pages": [{"title": "导出资料"}], "fingerprint": "proto-a"},
        ),
        patch.object(archive_service, "confirmed_project_memories", return_value=[]),
        patch.object(archive_service.project_flow_service, "list_flows", return_value=[]),
        patch.object(
            archive_service, "write_document", return_value={"copy_text": "# 已生成的内部初稿"}
        ) as generate,
    ):
        archive_service.write_archive(archive, session, ACTOR, "p1")
        generate.assert_called_once_with(archive["source"], "draft")
        text = render_markdown(archive)
        assert text == "# 已生成的内部初稿"
    source = archive["source"]
    assert (
        source["audience"] == "internal" and source["prototype"]["pages"][0]["title"] == "导出资料"
    )
    assert archive["source_hash"] == source["sourceHash"]
    feature = source["requirements"][0]
    assert feature["scope"] == "按选中的文件夹导出资料"
    assert feature["processes"][0]["name"] == "导出审批"
    assert feature["asset_code"] == "AT-01" and feature["asset_version"] == "1.0.0"
    assert source["acceptance"][0]["result"] == "只导出所选资料"
    assert "标准场景" not in canonical_json(source)
    for phrase in ("TC-01", case.title, "文件已归档", *case.steps, *case.expected, "已批准"):
        assert phrase in canonical_json(feature["test_cases"])


def test_archive_reads_only_frozen_rows_and_skips_excluded_hours():
    snapshot = {
        "requirements": [
            {
                "requirement_id": "frozen",
                "code": "F-01",
                "name": "查询资料",
                "origin": "greenfield",
                "custom_module_path": "资料管理/归档查询",
                "status": "included",
                "estimate": {"backend": 16},
                "acceptance_overrides": ["按编号检索"],
                "project_rules": [{"rule_id": "rule", "name": "只读限制", "statement": "禁止编辑"}],
            },
            {
                "requirement_id": "excluded",
                "code": "F-02",
                "name": "删除资料",
                "status": "excluded",
                "estimate": {"backend": 88},
                "acceptance_overrides": ["不得生成此验收用例"],
            },
        ],
    }
    # 锁版只能读取快照。版本装配时禁止回查当前草稿、标准库或原型。
    session = Mock(spec=Session)
    session.exec.side_effect = AssertionError("禁止读取当前需求")
    session.get.side_effect = AssertionError("禁止读取标准库")
    sections, _ = _assemble_sections(session, [], snapshot)
    archive = {
        **_archive(sections),
        "baseline": {"version": "R2"},
        "approved_hash": "a" * 64,
        "confirmation_questions": [{"question": "是否支持模糊查询", "answer": ""}],
        "quote_observations": [{"raw_text": "无关商务材料"}],
    }
    with (
        patch.object(
            archive_service, "latest_ready_prototype", side_effect=AssertionError("禁止查现有原型")
        ),
        patch.object(
            archive_service,
            "confirmed_project_memories",
            side_effect=AssertionError("禁止查现有记忆"),
        ),
        patch.object(
            archive_service.project_flow_service,
            "list_flows",
            side_effect=AssertionError("禁止查现有流程"),
        ),
        patch.object(
            archive_service, "write_document", return_value={"copy_text": "# 已归档的需求说明"}
        ) as generate,
    ):
        archive_service.write_archive(archive, session, ACTOR, "p1")
        source = archive["source"]
        assert source["prototype"] == {} and source["project"]["version"] == "R2"
        assert source["hours"]["total"] == 16 and not source["hours"]["hours_verified"]
        assert source["requirements"][0]["subgroup"] == "归档查询"
        assert source["requirements"][0]["rules"] == ["只读限制：禁止编辑"]
        assert source["acceptance"][0]["scenario"] == "按编号检索"
        assert source["excluded"][0]["name"] == "删除资料"
        assert "是否支持模糊查询" in canonical_json(source)
        assert "不得生成此验收用例" not in canonical_json(source)
        assert "无关商务材料" not in canonical_json(source)
        original = deepcopy(archive)
        assert render_markdown(archive) == render_markdown(archive) == "# 已归档的需求说明"
        assert original == archive and generate.call_count == 1


def test_missing_document_cannot_be_rendered_or_written_on_read():
    with (
        patch.object(writer, "_invoke_document_agent") as invoke,
        pytest.raises(HTTPException) as error,
    ):
        render_markdown(_archive([]))
    assert "DOCUMENT_NOT_GENERATED" in str(error.value.detail)
    invoke.assert_not_called()


def test_explicit_archive_uses_writer_and_blocks_invalid_model_responses():
    rows = [
        {
            "code": "R-01",
            "name": "查询资料",
            "description": "按编号查询已归档文件",
            "custom_module_path": "资料管理",
            "priority": "P0",
            "role": "经办人",
            "terminal": "网页端",
            "acceptance_overrides": ["已有资料时显示文件信息"],
        },
        {
            "code": "R-02",
            "name": "导出目录",
            "description": "导出指定的文件目录",
            "custom_module_path": "目录管理",
            "priority": "P1",
            "role": "经办人",
            "terminal": "网页端",
            "acceptance_overrides": ["目录为空时显示提示"],
        },
    ]
    session = Mock(spec=Session)
    sections, _ = _assemble_sections(session, [], {"requirements": rows})
    snapshot = {**_archive(sections), "baseline": {"version": "R2"}}
    archive = deepcopy(snapshot)
    with patch.object(writer, "_invoke_document_agent", side_effect=_result) as invoke:
        archive_service.write_archive(archive, session, ACTOR, "p1")
        text = render_markdown(archive)
        assert "核对档案的查询和导出范围" in text and "R2" in text
        assert "FR-01-01" in text and "FR-02-01" in text and text.count("异常与验收") == 2
        invoke.assert_called_once()
    with (
        patch.object(
            writer, "_invoke_document_agent", return_value={"ok": True, "data": {}}
        ) as invoke,
        pytest.raises(HTTPException) as error,
    ):
        archive_service.write_archive(snapshot, session, ACTOR, "p1")
    assert error.value.status_code == 502 and invoke.call_count == 2
    assert "document" not in snapshot


def test_matrix_remains_a_separate_document_kind():
    archive = {**_archive([]), "template": {"kind": "test_matrix", "name": "测试用例矩阵"}}
    text = render_markdown(archive)
    assert text.startswith("# 资料管理 · 测试用例矩阵")
    assert "## 4 功能需求" not in text
