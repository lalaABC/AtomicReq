"""回归测试：业务端识别与审批门禁。

覆盖两件真实需求：
- 从需求文本/页面清单推断业务端（不引入模型调用）
- 未获确认的 write_page / write_theme 必须被服务端拒绝
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.prototype.core.endpoints import detect_endpoints, endpoint_prefix_map  # noqa: E402


def _needed(result: dict) -> set[str]:
    return {e["id"] for e in result["endpoints"] if e["needed"]}


def test_prefix_map_stable():
    # 全系统统一三端：admin / mobile / screen
    assert endpoint_prefix_map() == {"mobile": "M", "admin": "A", "screen": "C"}


def test_no_pc_endpoint():
    result = detect_endpoints("做一个 PC 端管理页面，浏览器端使用")
    assert "pc" not in {e["id"] for e in result["endpoints"]}
    assert "admin" in _needed(result), "网页版/PC 类需求应归到管理后台"


# ---------------------------------------------------------------- 否定句


def test_negated_client_is_not_needed():
    result = detect_endpoints("只要一个管理后台，不要小程序")
    assert _needed(result) == {"admin"}


def test_negated_screen_is_not_needed():
    result = detect_endpoints("不需要大屏，只做后台")
    assert "screen" not in _needed(result)
    assert "admin" in _needed(result)


def test_negated_mobile_keeps_other_endpoints():
    result = detect_endpoints("不需要移动端，做后台和大屏")
    assert _needed(result) == {"admin", "screen"}


def test_positive_mention_still_wins_over_negation_elsewhere():
    """同一端在别处有正向提及时仍算需要。"""
    result = detect_endpoints("先不要小程序；但对居民要提供扫码上报的入口和小程序")
    assert "mobile" in _needed(result)


def test_portal_web_counts_as_admin():
    result = detect_endpoints("做一个网页版的门户网站")
    assert "admin" in _needed(result)


def test_detect_client_and_admin_from_text():
    result = detect_endpoints("居民可以小程序上报工单，后台管理员审核处理")
    assert {"mobile", "admin"} <= _needed(result)
    # 每个判定为需要的端都要给出理由
    for e in result["endpoints"]:
        if e["needed"]:
            assert e["reason"]


def test_detect_screen_from_keyword():
    result = detect_endpoints("做一个数据大屏驾驶舱，展示网格运行总览")
    assert "screen" in _needed(result)


# ---------------------------------------------------------------- 误判回归
#
# 两处真实误判：
# - 「做一个用户管理后台」被判需要用户端，因为裸「用户」命中了
# - 英文 "Approval ... mapping" 被判成用户端，因为 "app" 按子串匹配


def test_user_management_admin_is_not_client():
    result = detect_endpoints("做一个用户管理后台")
    assert _needed(result) == {"admin"}


def test_ascii_keyword_does_not_match_substring():
    result = detect_endpoints("Approval workflow console for mapping ops")
    assert "mobile" not in _needed(result)
    assert "admin" in _needed(result)


def test_ascii_app_as_standalone_word_still_matches():
    result = detect_endpoints("Build an app for residents to report issues")
    assert "mobile" in _needed(result)


def test_user_side_still_detected_via_specific_words():
    """去掉裸「用户」后，真正指向移动端的词仍要生效。"""
    result = detect_endpoints("居民通过小程序上报，用户可以查看进度")
    assert "mobile" in _needed(result)


def test_detect_by_page_prefix():
    """页面清单里的 id 前缀也能触发判定，即使文本没提。"""
    pages = [{"id": "M01", "name": "上报"}, {"id": "C01", "name": "总览"}]
    result = detect_endpoints("", pages)
    assert {"mobile", "screen"} <= _needed(result)


def test_empty_input_marks_nothing_needed_with_assumption():
    result = detect_endpoints("", [])
    assert _needed(result) == set()
    assert result["assumptions"]


def test_admin_only_raises_client_question():
    result = detect_endpoints("只做一个工单处理后台")
    assert "admin" in _needed(result)
    assert any("移动端" in q or "用户端" in q for q in result["openQuestions"])


def test_bridge_detect_endpoints_action():
    from app.prototype import agent_bridge

    result = agent_bridge.dispatch(
        {"action": "detect_endpoints", "text": "政民互动小程序 + 管理后台"}
    )
    assert result["ok"]
    ids = {e["id"] for e in result["data"]["endpoints"] if e["needed"]}
    assert {"mobile", "admin"} <= ids


# ---------------------------------------------------------------- 勾选可强制


def test_pages_outside_confirmed_endpoints():
    """确认时没勾的端，其页面应被判定为越界；传入非法/中文端名也不静默放行。"""
    from app.prototype.core.endpoints import (
        endpoint_for_page_id,
        normalize_endpoints,
        pages_outside_endpoints,
    )

    assert [endpoint_for_page_id(x) for x in ("A01", "M02", "C01", "T01")] == [
        "admin",
        "mobile",
        "screen",
        "",
    ]
    assert pages_outside_endpoints([{"id": "A01"}, {"id": "M02"}, {"id": "C01"}], ["admin"]) == [
        "M02",
        "C01",
    ]
    assert pages_outside_endpoints([{"id": "M02"}], []) == []
    # 非法/中文端名不再静默放行
    assert pages_outside_endpoints([{"id": "M02"}], ["不存在的端"]) == ["M02"]
    assert normalize_endpoints(["admin", "client", "screen"], strict=True) == [
        "admin",
        "mobile",
        "screen",
    ]
    with pytest.raises(ValueError, match="未知业务端"):
        normalize_endpoints(["PC后台"], strict=True)


def test_write_page_rejects_unconfirmed_endpoints(run_context):
    from app.prototype import agent_bridge

    result = agent_bridge.dispatch(
        {
            "action": "write_page",
            "planApproved": True,
            "approvedEndpoints": ["admin"],
            "id": "M02",
            "title": "移动页",
            "module": "x",
            "html": '<main data-region="main">移动页</main>',
        }
    )
    assert result["ok"] is False
    assert "M02" in result["error"]
    assert not (run_context / "config.js").exists(), "被拒绝时不应落盘"


def test_write_page_allows_confirmed_endpoints(run_context):
    from app.prototype import agent_bridge

    for pid, title in (("A01", "后台页"), ("M02", "移动页")):
        result = agent_bridge.dispatch(
            {
                "action": "write_page",
                "planApproved": True,
                "approvedEndpoints": ["admin", "mobile"],
                "id": pid,
                "title": title,
                "module": "x",
                "html": '<main data-region="main">内容</main>',
            }
        )
        assert result["ok"], result


def test_agent_argv_passes_matching_skills():
    """生成命令根据已确认业务端自动只加载对应端 Skill。"""
    from app.services.prototype_run_service import _skills_for_endpoints

    assert _skills_for_endpoints(["admin"]) == ["ui-admin"]
    assert _skills_for_endpoints(["admin", "mobile"]) == ["ui-admin", "ui-mobile"]
    assert _skills_for_endpoints(["screen", "client"]) == ["ui-screen", "ui-mobile"]


def test_write_page_rejects_pages_outside_confirmed_list(run_context):
    """用户在确认面板里取消的页面，模型不能再加回来。"""
    from app.prototype import agent_bridge

    result = agent_bridge.dispatch(
        {
            "action": "write_page",
            "planApproved": True,
            "approvedPages": ["A01"],
            "id": "A02",
            "title": "没有确认的页",
            "module": "x",
            "html": '<main data-region="main">越界</main>',
        }
    )
    assert result["ok"] is False
    assert "A02" in result["error"]
    assert not (run_context / "config.js").exists()


def test_write_page_allows_confirmed_pages(run_context):
    from app.prototype import agent_bridge

    for pid in ("A01", "A02"):
        result = agent_bridge.dispatch(
            {
                "action": "write_page",
                "planApproved": True,
                "approvedPages": ["A01", "A02"],
                "id": pid,
                "title": f"页面 {pid}",
                "module": "x",
                "html": '<main data-region="main">ok</main>',
            }
        )
        assert result["ok"], result
