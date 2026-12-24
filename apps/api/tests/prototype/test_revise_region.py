"""回归测试：revise_region 区块局部修订、targetRegion 保护、布局/媒体守卫与 --stdio 长驻桥接。"""

from __future__ import annotations

import io
import json
from typing import Any

import pytest
from app.prototype import agent_bridge, html_guard, page_renderer

TWO_REGION_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><title>工单台账</title></head>
<body>
  <section data-region="filter-bar"><input placeholder="搜索工单"></section>
  <section data-region="data-table">
    <table><tbody><tr><td>WO-001</td><td><button>查看</button></td></tr></tbody></table>
  </section>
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
            "title": "工单台账",
            "module": "工单管理",
            "approvedPages": ["A03", "A04"],
            "enforceLayout": True,
            "html": TWO_REGION_HTML,
        }
    )["ok"]
    return run_context


def test_revise_region_replaces_only_target_and_preserves_siblings(project):
    filter_html = (
        '<section data-region="filter-bar">'
        '<input placeholder="搜索工单"><select><option>全部</option></select>'
        "</section>"
    )
    res = agent_bridge.dispatch(
        {
            "action": "revise_region",
            "pageId": "A03",
            "region": "filter-bar",
            "summary": "增加状态下拉筛选",
            "enforceLayout": True,
            "planApproved": True,
            "html": filter_html,
        }
    )
    assert res["ok"], res
    assert res["data"]["region"] == "filter-bar"
    assert res["data"]["changed"] is True
    content = (project / "pages" / "admin" / "a03.html").read_text(encoding="utf-8")
    assert "全部" in content
    assert "WO-001" in content

    # 传错区块或缺失原区块直接报错
    missing = agent_bridge.dispatch(
        {
            "action": "revise_region",
            "pageId": "A03",
            "region": "no-such-region",
            "planApproved": True,
            "html": '<section data-region="no-such-region">x</section>',
        }
    )
    assert missing["ok"] is False and "HTML_REGION_NOT_FOUND" in missing["error"]


def test_revise_page_target_region_blocks_untouched_region_modification(project):
    bad_edit = TWO_REGION_HTML.replace("搜索工单", "搜单号").replace("WO-001", "TAMPERED")
    res = agent_bridge.dispatch(
        {
            "action": "revise_page",
            "pageId": "A03",
            "targetRegion": "filter-bar",
            "planApproved": True,
            "enforceLayout": True,
            "html": bad_edit,
        }
    )
    assert res["ok"] is False
    assert "HTML_UNTOUCHED_REGION_MODIFIED" in res["error"]


@pytest.mark.parametrize(
    ("html", "kwargs", "expected_code"),
    [
        (
            '<section data-region="a">'
            "<button onclick=\"ProtoKit.toast('已跳转到M02')\">go</button>"
            '</section><section data-region="b">ok</section>',
            {"page_id": "M01", "channel": "mobile"},
            "HTML_FAKE_NAV_TOAST",
        ),
        (
            '<section data-region="a"><button data-nav="M99">go</button></section>'
            '<section data-region="b">ok</section>',
            {"page_id": "M01", "channel": "mobile", "allowed_page_ids": ["M01", "M02"]},
            "HTML_NAV_TARGET_UNKNOWN",
        ),
        (
            '<section data-region="a">'
            '<div class="card"><div class="card">内层</div></div>'
            '</section><section data-region="b">ok</section>',
            {"page_id": "M01", "channel": "mobile"},
            "HTML_NESTED_CARD",
        ),
        (
            '<aside class="admin-sidebar">导航</aside>'
            '<section data-region="a">ok</section><section data-region="b">ok</section>',
            {"page_id": "A01", "channel": "admin"},
            "HTML_SHELL_DUPLICATED",
        ),
        (
            '<nav class="bottom-tabbar">Tab</nav>'
            '<section data-region="a">ok</section><section data-region="b">ok</section>',
            {"page_id": "M01", "channel": "mobile"},
            "HTML_SHELL_DUPLICATED",
        ),
        (
            '<section data-region="c"><div id="c1"></div></section>'
            '<section data-region="d">kpi</section>'
            '<script>echarts.init(document.getElementById("c1"))</script>',
            {"page_id": "C01", "channel": "screen"},
            "HTML_CHART_HEIGHT_MISSING",
        ),
        (
            '<section data-region="only-one">只有一块</section>',
            {"page_id": "A01", "channel": "admin", "enforce_layout": True},
            "HTML_REGION_COUNT_INVALID",
        ),
    ],
)
def test_html_guard_deterministically_rejects_violations(
    html: str, kwargs: dict[str, Any], expected_code: str
):
    with pytest.raises(html_guard.HtmlValidationError) as exc:
        html_guard.process_page_html(html, **kwargs)
    assert exc.value.code == expected_code


def test_html_guard_picsum_lazy_and_table_warnings():
    btns = "<button>1</button><button>2</button><button>3</button><button>4</button>"
    rows_html = "".join(f"<tr><td>{i}</td><td>{btns}</td></tr>" for i in range(2))
    img = '<img src="https://picsum.photos/seed/milk/200/200" alt="图">'
    html = (
        f'<section data-region="hero">{img}</section>'
        f'<section data-region="tbl"><table><tbody>{rows_html}</tbody></table></section>'
    )
    res = html_guard.process_page_html(html, page_id="A01", channel="admin", enforce_layout=True)
    assert 'loading="lazy"' in res["html"]
    assert len(res["warnings"]) == 2
    assert any("行数" in w for w in res["warnings"])
    assert any("末列" in w for w in res["warnings"])


def test_stdio_persistent_bridge_handles_multiple_requests(run_context, monkeypatch):
    _ = run_context
    agent_bridge.dispatch(
        {
            "action": "write_theme",
            "projectName": "冷链平台",
            "themeName": "冷链蓝",
            "css": ":root { --brand: #0284C7; }",
            "planApproved": True,
        }
    )
    monkeypatch.setattr(
        "sys.stdin",
        io.StringIO(
            json.dumps({"id": "1", "action": "inspect_project"})
            + "\n"
            + json.dumps({"id": "2", "action": "detect_endpoints", "text": "管理后台和小程序"})
            + "\n"
        ),
    )
    buf = io.StringIO()
    monkeypatch.setattr("sys.stdout", buf)
    assert agent_bridge.run_stdio() == 0
    lines = [json.loads(line) for line in buf.getvalue().splitlines() if line.strip()]
    assert [line["id"] for line in lines] == ["1", "2"]
    assert lines[0]["ok"] is True
    assert any(ep["id"] == "admin" and ep["needed"] for ep in lines[1]["data"]["endpoints"])


def test_page_renderer_routes_and_reserves_json_runner():
    assert page_renderer.channel_for_page("M01") == "mobile"
    assert page_renderer.channel_for_page("C01") == "screen"
    assert page_renderer.channel_for_page("T01") == "kiosk"
    assert page_renderer.agent_id_for_channel("mobile") == "prototype-mobile-agent"
    assert page_renderer.agent_id_for_channel("admin") == "prototype-admin-agent"
    assert page_renderer.agent_id_for_channel("screen") == "prototype-screen-agent"
    assert page_renderer.agent_id_for_channel("C01") == "prototype-screen-agent"
    assert page_renderer.agent_id_for_channel("M01") == "prototype-mobile-agent"
    assert page_renderer.resolve_page_renderer("A01") == "llm"
    assert (
        page_renderer.resolve_page_renderer(
            "A01", {"renderer": "json-runner", "schema": {"pattern": "table"}}
        )
        == "json-runner"
    )
    schema = page_renderer.AdminPageSchema(
        page_id="A01",
        title="订单台账",
        module="订单",
        pattern="table",
    )
    with pytest.raises(NotImplementedError, match="prototype-admin-agent"):
        page_renderer.render_admin_json_page(schema)
