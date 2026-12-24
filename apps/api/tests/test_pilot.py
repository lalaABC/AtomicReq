from app.services import pilot_service


def _report() -> dict:
    return {
        "total": 4,
        "items": [
            {
                "brief_id": "RF-001",
                "project": "测试项目A",
                "text": "导出订单",
                "action": "export",
                "object": "订单",
                "template_code": "CAP-EXPORT-DATA",
                "atom_code": "REQ-A",
                "atom_ok": True,
                "missing_slots": [],
                "review_required": False,
                "recognized": True,
            },
            {
                "brief_id": "RF-002",
                "project": "测试项目A",
                "text": "查看订单列表",
                "action": "view_list",
                "object": "订单",
                "template_code": "CAP-VIEW-LIST",
                "atom_code": None,
                "atom_ok": False,
                "missing_slots": ["atom_instance"],
                "review_required": True,
                "recognized": True,
            },
            {
                "brief_id": "RF-003",
                "project": "测试项目B",
                "text": "随机噪声文本",
                "action": "",
                "object": "",
                "template_code": None,
                "atom_code": None,
                "atom_ok": False,
                "missing_slots": [],
                "review_required": False,
                "recognized": False,
            },
            {
                "brief_id": "RF-004",
                "project": "测试项目B",
                "text": "修改客户",
                "action": "edit",
                "object": "客户",
                "template_code": "CAP-EDIT-RECORD",
                "atom_code": "REQ-B",
                "atom_ok": True,
                "missing_slots": [],
                "review_required": False,
                "recognized": True,
            },
        ],
    }


def test_workbook_suggestions_follow_rules():
    rows = pilot_service.build_workbook(_report())
    by_id = {row["brief_id"]: row for row in rows}
    assert by_id["RF-001"]["建议决策"] == "通过"
    assert by_id["RF-002"]["建议决策"] == "补充"
    assert by_id["RF-003"]["建议决策"] == "拒绝"
    assert by_id["RF-001"]["匹配模板"] == "CAP-EXPORT-DATA"
    assert by_id["RF-001"]["匹配原子"] == "REQ-A"


def test_score_unannotated_is_not_yet():
    metrics = pilot_service.score_annotations(_report(), [])
    assert metrics["annotated"] == 0
    assert metrics["approval_accuracy"] is None
    assert metrics["verdict"] == "NOT_YET"


def test_score_annotated_approval_accuracy():
    annotations = [
        {"brief_id": "RF-001", "人工决策": "通过", "是否准确": "1", "人工修改说明": ""},
        {"brief_id": "RF-002", "人工决策": "拒绝", "是否准确": "1", "人工修改说明": ""},
        {"brief_id": "RF-004", "人工决策": "修改", "是否准确": "1", "人工修改说明": "换原子"},
    ]
    metrics = pilot_service.score_annotations(_report(), annotations)
    assert metrics["annotated"] == 3
    assert metrics["approved"] == 1
    assert metrics["approved_accurate"] == 1
    assert metrics["approval_accuracy"] == 1.0
    assert metrics["modification_rate"] == pytest.approx(0.3333, abs=1e-4)
    assert metrics["verdict"] == "PASS (≥85%)"


def test_score_below_threshold_is_not_yet():
    annotations = [
        {"brief_id": "RF-001", "人工决策": "通过", "是否准确": "1", "人工修改说明": ""},
        {"brief_id": "RF-004", "人工决策": "通过", "是否准确": "0", "人工修改说明": "模板选错"},
        {"brief_id": "RF-003", "人工决策": "拒绝", "是否准确": "1", "人工修改说明": ""},
    ]
    metrics = pilot_service.score_annotations(_report(), annotations)
    assert metrics["approval_accuracy"] == 0.5
    assert metrics["verdict"] == "NOT_YET"


import pytest  # noqa: E402
