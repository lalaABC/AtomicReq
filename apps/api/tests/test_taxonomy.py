from app.extract.taxonomy import classify_row


def _row(**overrides: str) -> dict[str, str]:
    row = {
        "分类": "订单",
        "动作": "查看",
        "成员数": "10",
        "证据总数": "5",
        "复核状态": "ready_for_review",
        "复核原因": "",
        "代表陈述": "用户在小程序查看订单",
        "族名称": "查看订单",
    }
    row.update(overrides)
    return row


def test_core_family_is_foundation() -> None:
    assert classify_row(_row()) == ("foundation", "core")


def test_noncore_family_is_general() -> None:
    assert classify_row(_row(分类="教育", 动作="查看")) == ("general", "noncore")


def test_unclassified_singleton_is_rejected() -> None:
    assert (
        classify_row(
            _row(分类="未分类", 动作="查看", 成员数="1", 代表陈述="用户在小程序查看泛需求")
        )[0]
        == "rejected"
    )


def test_unclassified_multi_goes_to_review() -> None:
    assert classify_row(
        _row(分类="未分类", 动作="查看", 成员数="3", 代表陈述="用户在小程序查看地图")
    ) == ("review", "unclassified_multi")


def test_action_category_mismatch_goes_to_review() -> None:
    assert classify_row(_row(分类="订单", 动作="登录")) == (
        "review",
        "action_category_mismatch",
    )
