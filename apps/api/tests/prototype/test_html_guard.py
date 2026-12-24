"""HTML/CSS 安全守卫与自动注入测试（选项 C 核心边界）。"""

from __future__ import annotations

import pytest
from app.prototype import html_guard

VALID_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><title>冷链订单列表</title></head>
<body>
  <header data-region="page-header"><h1>冷链订单列表</h1></header>
  <section data-region="data-table">
    <table><tr><td>CC-2026-001</td></tr></table>
  </section>
  <script>
    document.addEventListener('DOMContentLoaded', () => {
      const rows = [{ id: 'CC-2026-001', temp: '-18℃' }];
      console.log(rows.length);
    });
  </script>
</body>
</html>"""


def test_process_page_html_injects_theme_page_id_fa_and_annotate():
    theme_css = ":root { --brand: #0F766E; } .card { border-radius: 10px; }"
    res = html_guard.process_page_html(
        VALID_HTML, page_id="A01", title="冷链订单列表", theme_css=theme_css
    )
    out = res["html"]
    assert res["regions"] == ["page-header", "data-table"]
    assert 'data-page-id="A01"' in out
    assert "<style data-proto-theme>" in out
    assert "--brand: #0F766E" in out
    assert "/static/vendor/fontawesome-all.min.css" in out
    assert "/static/annotate.js" in out
    assert html_guard.validate_stored_page_html(out, page_id="A01") == ["page-header", "data-table"]


def test_echarts_script_auto_injected_when_used():
    html = """<main data-region="chart-panel"><div id="c" style="height:260px"></div></main>
    <script>const chart = echarts.init(document.getElementById('c'));</script>"""
    res = html_guard.process_page_html(html, page_id="C01", title="冷链大屏")
    assert "/static/vendor/echarts.min.js" in res["html"]


def test_missing_data_region_is_rejected():
    with pytest.raises(html_guard.HtmlValidationError) as exc:
        html_guard.process_page_html("<main><h1>没有区块标记</h1></main>", page_id="A02")
    assert exc.value.code == "HTML_REGION_REQUIRED"


@pytest.mark.parametrize(
    "bad_html,expected_code",
    [
        ('<div data-region="a"><iframe src="x.html"></iframe></div>', "HTML_FORBIDDEN_TAG"),
        (
            '<div data-region="a"><script src="https://evil.example/a.js"></script></div>',
            "HTML_EXTERNAL_URL",
        ),
        (
            '<div data-region="a"><img src="https://cdn.example/a.png"></div>',
            "HTML_EXTERNAL_URL",
        ),
        (
            '<div data-region="a"><script>fetch("/api/v1/projects")</script></div>',
            "HTML_UNSAFE_SCRIPT",
        ),
        (
            '<div data-region="a"><script>console.log(window.top.localStorage)</script></div>',
            "HTML_UNSAFE_SCRIPT",
        ),
        (
            '<div data-region="a"><script>const c = document.cookie;</script></div>',
            "HTML_UNSAFE_SCRIPT",
        ),
        (
            '<div data-region="a"><script>localStorage.setItem("k","v")</script></div>',
            "HTML_UNSAFE_SCRIPT",
        ),
        (
            '<div data-region="a" onclick="eval(1)">点我</div>',
            "HTML_UNSAFE_SCRIPT",
        ),
        # 方括号索引绕过：点号黑名单拦不住，必须同样拦下
        (
            '<div data-region="a"><script>window["top"].location = "/"</script></div>',
            "HTML_UNSAFE_SCRIPT",
        ),
        (
            "<div data-region=\"a\"><script>const d = window['parent'].document;</script></div>",
            "HTML_UNSAFE_SCRIPT",
        ),
        (
            '<div data-region="a"><script>const c = document["cookie"];</script></div>',
            "HTML_UNSAFE_SCRIPT",
        ),
        (
            '<div data-region="a"><script>globalThis["fetch"]("/api")</script></div>',
            "HTML_UNSAFE_SCRIPT",
        ),
    ],
)
def test_unsafe_html_patterns_are_blocked(bad_html, expected_code):
    with pytest.raises(html_guard.HtmlValidationError) as exc:
        html_guard.process_page_html(bad_html, page_id="A03")
    assert exc.value.code == expected_code


@pytest.mark.parametrize(
    "safe_html",
    [
        '<div data-region="a"><script>const rows = window["rows"] || [];</script></div>',
        '<div data-region="a"><script>const open = cards["open"];</script></div>',
        '<div data-region="a"><script>const t = document["title"];</script></div>',
    ],
)
def test_bracket_index_on_ordinary_data_is_allowed(safe_html):
    """普通业务数据的方括号取值不能误报。"""
    assert html_guard.process_page_html(safe_html, page_id="A04")["html"]


def test_validate_theme_css_rejects_import_and_external_url():
    assert html_guard.validate_theme_css(":root { --p: #1677ff; }")
    with pytest.raises(html_guard.HtmlValidationError):
        html_guard.validate_theme_css('@import url("https://fonts.googleapis.com/a.css");')
    with pytest.raises(html_guard.HtmlValidationError):
        html_guard.validate_theme_css("body { background: url(https://evil.test/bg.png); }")


def test_strip_injected_for_edit_removes_theme_and_annotate():
    res = html_guard.process_page_html(
        VALID_HTML, page_id="A01", theme_css=":root { --p: #123456; }"
    )
    stripped = html_guard.strip_injected_for_edit(res["html"])
    assert "annotate.js" not in stripped
    assert "data-proto-theme" not in stripped
    assert "冷链订单列表" in stripped
