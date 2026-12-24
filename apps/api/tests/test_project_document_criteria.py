"""纯内存检查草稿和锁版文档的验收取数范围。"""

from unittest.mock import Mock, patch

import pytest
from app.core.actor import Actor
from app.models import AcceptanceCriterion, AtomVersion
from app.services import project_service
from app.services.project_document import build_export_context
from sqlmodel import Session

ACTOR = Actor(user_id="u", tenant_id="t", role="pm")


def _context(session, rows, locked):
    project = {
        "id": "p",
        "code": "P",
        "name": "归档",
        "revision_locked": locked,
        "requirements": rows,
    }
    with patch.object(project_service, "get_project", return_value=project):
        return build_export_context(session, ACTOR, "p")


@pytest.mark.parametrize("locked", [False, True], ids=["草稿", "待评审"])
def test_batch_criteria_and_project_overrides(locked):
    first = AtomVersion(
        id="v1",
        tenant_id="t",
        atom_id="a",
        semver="1.0.0",
        content_hash="a",
        statement="归档资料",
        acceptance=[{"seq": 7, "scenario": "原结果"}, {"seq": 1, "scenario": "保留"}],
    )
    second = AtomVersion(
        id="v2", tenant_id="t", atom_id="b", semver="1.0.0", content_hash="b", statement="查询资料"
    )
    additions = [
        AcceptanceCriterion(owner_type="atom_version", owner_id=key, seq=seq, scenario=name)
        for key, seq, name in [("v1", 7, "更新"), ("v2", 1, "另一版本"), ("v1", 3, "新增")]
    ]
    session = Mock(spec=Session)
    session.exec.side_effect = [Mock(all=lambda: [first, second]), Mock(all=lambda: additions)]
    row = {"atom_version_id": "v1"}
    rows = [
        row,
        {"atom_version_id": "v2"},
        {**row, "acceptance_overrides": ["项目自定"]},
        {**row, "atom_version": {}},
        {**row, "atom_version": None},
    ]
    items = _context(session, rows, locked)["items"]
    assert session.exec.call_count == 2
    assert [[a["scenario"] for a in item["acceptance"]] for item in items] == [
        ["保留", "新增", "更新"],
        ["另一版本"],
        ["项目自定"],
        [],
        [],
    ]


def test_embedded_version_never_queries_live_library():
    rows = [
        {"atom_version_id": "v1", "atom_version": {"acceptance": ["锁版记录"]}},
        {"atom_version_id": "v2", "atom_version": None},
    ]
    session = Mock(spec=Session)
    items = _context(session, rows, True)["items"]
    assert items[0]["acceptance"][0]["scenario"] == "锁版记录"
    assert items[1]["acceptance"] == []
    assert not session.mock_calls
