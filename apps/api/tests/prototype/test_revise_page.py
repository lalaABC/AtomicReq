"""回归测试：read_page / revise_page（直接 HTML 局部修订、审批、锁页与 changed 判定）。"""

from __future__ import annotations

import pytest
from app.prototype import agent_bridge

INITIAL_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><title>工单列表</title></head>
<body>
  <section data-region="filter-bar"><input placeholder="搜索工单"></section>
  <section data-region="data-table"><table><tr><td>WO-001</td></tr></table></section>
</body>
</html>"""


@pytest.fixture()
def project(run_context):
    assert agent_bridge.dispatch(
        {
            "action": "write_theme",
            "projectName": "冷链平台",
            "themeName": "冷链蓝",
            "css": ":root { --brand: #0284C7; }",
            "planApproved": True,
        }
    )["ok"]
    assert agent_bridge.dispatch(
        {
            "action": "write_page",
            "planApproved": True,
            "id": "A03",
            "title": "工单列表",
            "module": "工单管理",
            "html": INITIAL_HTML,
        }
    )["ok"]
    return run_context


def test_read_page_returns_clean_html_and_theme(project):
    res = agent_bridge.dispatch({"action": "read_page", "pageId": "A03"})
    assert res["ok"], res
    assert "WO-001" in res["data"]["html"]
    assert "annotate.js" not in res["data"]["html"]
    assert "data-proto-theme" not in res["data"]["html"]
    assert "--brand: #0284C7" in res["data"]["themeCss"]


def test_revise_page_updates_html_and_reports_changed(project):
    edited = INITIAL_HTML.replace("WO-001", "WO-001-冷链加急")
    res = agent_bridge.dispatch(
        {
            "action": "revise_page",
            "pageId": "A03",
            "html": edited,
            "summary": "增加冷链加急标识",
            "planApproved": True,
        }
    )
    assert res["ok"], res
    assert res["data"]["changed"] is True
    content = (project / "pages" / "admin" / "a03.html").read_text(encoding="utf-8")
    assert "WO-001-冷链加急" in content
    assert "--brand: #0284C7" in content
    assert 'data-page-id="A03"' in content
    assert "/static/annotate.js" in content

    # 相同 HTML 再提交应报告 changed=False
    noop = agent_bridge.dispatch(
        {
            "action": "revise_page",
            "pageId": "A03",
            "html": edited,
            "planApproved": True,
        }
    )
    assert noop["ok"] and noop["data"]["changed"] is False


def test_revise_page_requires_approval_and_respects_lock_and_security(project):
    unapproved = agent_bridge.dispatch(
        {"action": "revise_page", "pageId": "A03", "html": INITIAL_HTML}
    )
    assert unapproved["ok"] is False and "planApproved" in unapproved["error"]

    locked = agent_bridge.dispatch(
        {
            "action": "revise_page",
            "pageId": "A03",
            "html": INITIAL_HTML,
            "lockedPages": ["A03"],
            "planApproved": True,
        }
    )
    assert locked["ok"] is False and "人工精修锁" in locked["error"]

    unsafe = agent_bridge.dispatch(
        {
            "action": "revise_page",
            "pageId": "A03",
            "html": '<main data-region="a"><script>fetch("/api/v1/x")</script></main>',
            "planApproved": True,
        }
    )
    assert unsafe["ok"] is False and "HTML_UNSAFE_SCRIPT" in unsafe["error"]


def test_revise_unknown_page_errors(project):
    res = agent_bridge.dispatch(
        {
            "action": "revise_page",
            "pageId": "A99",
            "html": INITIAL_HTML,
            "planApproved": True,
        }
    )
    assert res["ok"] is False and "A99" in res["error"]
