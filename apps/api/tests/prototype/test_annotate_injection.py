"""回归测试：页面标注锚点注入与离线 ZIP 打包（含 index.html、vendor、annotate.js、theme.css）。"""

from __future__ import annotations

import io
import zipfile

import pytest
from app.prototype import agent_bridge, package_prototype, paths

SAMPLE_HTML = '<main data-region="overview"><h1>运营总览</h1></main>'


@pytest.mark.parametrize(
    "page_id,channel", [("A01", "admin"), ("M01", "mobile"), ("C01", "screen")]
)
def test_write_page_injects_page_id_and_annotate(run_context, page_id, channel):
    res = agent_bridge.dispatch(
        {
            "action": "write_page",
            "id": page_id,
            "title": "业务页",
            "module": "核心模块",
            "html": SAMPLE_HTML,
            "planApproved": True,
        }
    )
    assert res["ok"], res
    assert res["data"]["channel"] == channel
    content = (run_context / "pages" / channel / f"{page_id.lower()}.html").read_text(
        encoding="utf-8"
    )
    assert f'data-page-id="{page_id}"' in content
    assert '<script src="/static/annotate.js"></script>' in content


def test_annotate_script_exists():
    annotate = paths.STATIC_DIR / "annotate.js"
    assert annotate.is_file()
    source = annotate.read_text(encoding="utf-8")
    assert "proto-annotate" in source
    assert "window.top.localStorage" not in source


def test_offline_zip_rewrites_assets_and_includes_theme_and_annotate(run_context):
    assert agent_bridge.dispatch(
        {
            "action": "write_theme",
            "projectName": "冷链平台",
            "themeName": "冷链蓝",
            "css": ":root { --brand: #0284C7; }",
            "planApproved": True,
        }
    )["ok"]
    for pid, title in (("A01", "调度看板"), ("M01", "司机接单"), ("C01", "温控大屏")):
        assert agent_bridge.dispatch(
            {
                "action": "write_page",
                "id": pid,
                "title": title,
                "module": "调度",
                "html": SAMPLE_HTML,
                "planApproved": True,
            }
        )["ok"]

    zip_bytes, page_count = package_prototype.build_offline_zip_bytes(run_context, name="冷链平台")
    assert page_count == 3
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = set(zf.namelist())
        assert any(n.endswith("/index.html") for n in names)
        assert any(n.endswith("/assets/annotate.js") for n in names)
        assert any(n.endswith("/assets/shell-bridge.js") for n in names)
        assert any(n.endswith("/assets/vendor/fontawesome-all.min.css") for n in names)
        assert any(n.endswith("/pages/theme.css") for n in names)
        assert not any("page-specs.json" in n for n in names)
        a01_name = next(n for n in names if n.endswith("/pages/admin/a01.html"))
        a01_html = zf.read(a01_name).decode("utf-8")
        assert "../../assets/annotate.js" in a01_html
        assert "/static/annotate.js" not in a01_html
        # 主题桥接脚本同样随包落地并改写成相对路径
        assert "../../assets/shell-bridge.js" in a01_html
        assert "/static/shell-bridge.js" not in a01_html
        # 入口页三个 iframe 统一带沙箱（file:// 下由内联脚本补 allow-same-origin）
        index_html = zf.read(next(n for n in names if n.endswith("/index.html"))).decode("utf-8")
        assert index_html.count('sandbox="allow-scripts allow-forms"') == 3
        assert "allow-scripts allow-forms allow-same-origin" in index_html
