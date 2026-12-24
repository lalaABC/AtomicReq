from app.extract.context_spreadsheet import _spreadsheet_contexts
from app.extract.context_text import _meaningful_path, _role, _terminal


def test_meaningful_path_drops_locators_and_sheet_names() -> None:
    assert _meaningful_path(["Sheet1", "块 12", "首页", "商品详情页"]) == [
        "首页",
        "商品详情页",
    ]
    assert _meaningful_path(["第 1 页 / 块 254", "登录/注册页"]) == ["登录/注册页"]


def test_terminal_and_role_patterns() -> None:
    assert _terminal("员工手机端APP") == "APP"
    assert _terminal("客户端（PC网站）") == "PC网站"
    assert _terminal("平台PC管理后台") == "PC后台"
    assert _role("商家端订单") == "商家"
    assert _role("管理员审核") == "管理员"


def test_spreadsheet_forward_fills_hierarchy_cells() -> None:
    records = [
        {
            "candidate_id": "c1",
            "source_file": "demo.xlsx",
            "source_title": "CRM",
            "statement": "员工使用后台分发的账号和密码登录",
            "locator": {
                "sheet": "Sheet1",
                "row": 4,
                "cells": ["移动端APP/小程序", "登录认证", "账号密码登录", "员工登录"],
            },
        },
        {
            "candidate_id": "c2",
            "source_file": "demo.xlsx",
            "source_title": "CRM",
            "statement": "录入客户信息",
            "locator": {
                "sheet": "Sheet1",
                "row": 6,
                "cells": ["", "商机管理", "商机录入", "录入客户信息"],
            },
        },
    ]
    contexts = _spreadsheet_contexts("demo.xlsx", records)
    assert contexts["c1"].source == "xlsx_columns"
    assert "登录认证" in contexts["c1"].path
    assert contexts["c2"].path[-1] == "录入客户信息"
    assert "商机管理" in contexts["c2"].path
    assert "商机录入" in contexts["c2"].path
    assert "移动端APP/小程序" not in contexts["c2"].path


def test_spreadsheet_header_row_is_not_propagated() -> None:
    records = [
        {
            "candidate_id": "h1",
            "source_file": "demo.xlsx",
            "source_title": "功能清单",
            "statement": "功能模块 子模块 功能描述",
            "locator": {
                "sheet": "Sheet1",
                "row": 1,
                "cells": ["功能模块", "子模块", "功能描述"],
            },
        },
        {
            "candidate_id": "h2",
            "source_file": "demo.xlsx",
            "source_title": "功能清单",
            "statement": "查看订单",
            "locator": {
                "sheet": "Sheet1",
                "row": 2,
                "cells": ["", "订单管理", "查看订单"],
            },
        },
    ]
    contexts = _spreadsheet_contexts("demo.xlsx", records)
    assert contexts["h1"].source == "xlsx_header"
    assert contexts["h2"].path[-1] == "查看订单"
    assert all("功能模块" not in part for part in contexts["h2"].path)
