"""原型跨页共用组件包（ProtoKit）、规划去重与离线打包测试。"""

from __future__ import annotations

import io
import zipfile

import pytest
from app.prototype import agent_bridge, components_guard, html_guard, package_prototype
from app.services import prototype_run_stream


def test_components_guard_validates_and_inlines() -> None:
    js = (
        "window.ProtoKit = {"
        "DATA: { org: '示例机构', items: [{ id: 1 }] },"
        "render: function () { return '<i data-lucide=\"store\"></i>'; }"
        "};"
    )
    cleaned = components_guard.validate_components_js(js)
    assert "ProtoKit" in cleaned

    res = html_guard.process_page_html(
        '<div data-region="main-list"><div data-component="entity-header"></div></div>',
        page_id="M01",
        title="列表页",
        theme_css=":root { --primary: #2563eb; }",
        components_js=cleaned,
    )
    assert "<script data-proto-components>" in res["html"]
    assert "/static/vendor/lucide.min.js" in res["html"]
    stripped = html_guard.strip_injected_for_edit(res["html"])
    assert "data-proto-components" not in stripped


@pytest.mark.parametrize(
    "bad_js",
    [
        "fetch('/api/secret')",
        "window.top.location = 'x'",
        "var x = '</script><script>alert(1)</script>';",
        "localStorage.setItem('a', 'b')",
    ],
)
def test_components_guard_blocks_unsafe_scripts(bad_js: str) -> None:
    with pytest.raises(html_guard.HtmlValidationError):
        components_guard.validate_components_js(bad_js)


def test_plan_check_validates_shared_components_and_duplicate_names() -> None:
    res = agent_bridge.dispatch(
        {
            "action": "plan_check",
            "pages": [
                {"id": "M01", "name": "首页", "module": "前台", "channel": "mobile"},
                {"id": "M02", "name": "首页", "module": "通用", "channel": "mobile"},
            ],
            "sharedComponents": [
                {"id": "entity-header", "name": "主体头卡", "usedBy": ["M01", "M02"]},
                {"id": "entity-header", "name": "重复组件"},
            ],
        }
    )
    assert res["ok"] is True
    assert res["data"]["valid"] is False
    issues_text = " ".join(res["data"]["issues"])
    assert "同端存在重名页面" in issues_text
    assert "共用组件 id 重复" in issues_text


def test_bridge_write_components_inlines_into_pages_and_packages_offline(run_context) -> None:
    out_dir = run_context

    res_theme = agent_bridge.dispatch(
        {
            "action": "write_theme",
            "planApproved": True,
            "themeName": "测试主题",
            "css": ":root { --primary: #1b5faa; --radius-card: 12px; }",
        }
    )
    assert res_theme["ok"] is True

    res_comp = agent_bridge.dispatch(
        {
            "action": "write_components",
            "planApproved": True,
            "dataKeys": ["meta", "records"],
            "components": [
                {
                    "id": "entity-header",
                    "name": "主体头卡",
                    "kind": "block",
                    "usedBy": ["M01", "M02"],
                    "props": 'data-component="entity-header"',
                    "description": "统一展示主体基础信息与快捷入口",
                }
            ],
            "js": "window.ProtoKit = { DATA: { meta: { title: '通用演示' }, records: [] } };",
        }
    )
    assert res_comp["ok"] is True
    assert (out_dir / "pages" / "components.js").is_file()
    assert (out_dir / "components.json").is_file()

    res_read = agent_bridge.dispatch({"action": "read_components"})
    assert res_read["ok"] is True
    assert "entity-header" in res_read["data"]["guide"]

    res_page = agent_bridge.dispatch(
        {
            "action": "write_page",
            "planApproved": True,
            "approvedEndpoints": ["mobile"],
            "approvedPages": ["M01"],
            "id": "M01",
            "title": "列表页",
            "module": "核心",
            "channel": "mobile",
            "html": '<section data-region="list-body"><div>列表内容</div></section>',
        }
    )
    assert res_page["ok"] is True
    written_html = (out_dir / "pages" / "mobile" / "m01.html").read_text(encoding="utf-8")
    assert "<script data-proto-components>" in written_html
    assert "window.ProtoKit" in written_html

    res_read_page = agent_bridge.dispatch({"action": "read_page", "pageId": "M01"})
    assert res_read_page["ok"] is True
    assert "data-proto-components" not in res_read_page["data"]["html"]
    assert "entity-header" in res_read_page["data"]["componentsGuide"]

    zip_bytes, page_count = package_prototype.build_offline_zip_bytes(out_dir, name="demo-proto")
    assert page_count == 1
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = set(zf.namelist())
    assert any(name.endswith("assets/vendor/lucide.min.js") for name in names)
    assert any(name.endswith("pages/components.js") for name in names)
    assert any(name.endswith("components.json") for name in names)


def test_stream_parses_shared_components_marker() -> None:
    trace = prototype_run_stream.new_trace()
    intercepted, sse = prototype_run_stream.consume_structured_line(
        '@@SHARED_COMPONENTS@@{"components":[{"id":"item-card","name":"业务卡片","usedBy":["M01","M02"]}],"dataKeys":["records"]}',
        "generate",
        trace,
    )
    assert intercepted is True
    assert sse is not None
    assert '"type": "shared_components"' in sse
    assert len(trace["sharedComponents"]) == 1
    assert trace["sharedComponents"][0]["id"] == "item-card"
