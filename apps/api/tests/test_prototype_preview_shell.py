"""回归测试：嵌入态预览首帧无双层手机壳、H5 预览首帧直接按 data-variant 渲染无小程序闪屏。"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from app.api.routes import prototype_preview


def test_viewer_embed_sets_first_paint_embed_attr(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "config.js").write_text("window.prototypeConfig = {};", encoding="utf-8")
    proto = SimpleNamespace(id="prt_1", tenant_id="ten_1", name="鸡蛋价格")
    dummy: Any = cast(Any, SimpleNamespace())

    monkeypatch.setattr(
        prototype_preview, "_require_matched_preview", lambda pid, req, sess: (proto, None)
    )
    monkeypatch.setattr(
        prototype_preview, "_resolve_preview_root", lambda p, rid, sess: (tmp_path, "")
    )

    embed_resp = prototype_preview.viewer("prt_1", request=dummy, session=dummy, embed="1")
    embed_html = bytes(embed_resp.body).decode("utf-8")
    assert '<html lang="zh-CN" data-embed="1">' in embed_html
    assert 'html[data-embed="1"] #phoneFrame' in embed_html

    standalone_resp = prototype_preview.viewer("prt_1", request=dummy, session=dummy, embed="")
    standalone_html = bytes(standalone_resp.body).decode("utf-8")
    assert '<html lang="zh-CN" data-embed="1">' not in standalone_html


def test_mobile_preview_sets_first_paint_h5_variant(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / "config.js").write_text(
        'window.prototypeConfig = { project: { name: "鸡蛋价格" }, routes: [] };',
        encoding="utf-8",
    )
    proto = SimpleNamespace(id="prt_1", tenant_id="ten_1", name="鸡蛋价格")
    dummy: Any = cast(Any, SimpleNamespace())

    monkeypatch.setattr(
        prototype_preview, "_require_matched_preview", lambda pid, req, sess: (proto, None)
    )
    monkeypatch.setattr(
        prototype_preview, "_resolve_preview_root", lambda p, rid, sess: (tmp_path, "")
    )
    monkeypatch.setattr(prototype_preview.preview_helpers, "mobile_variant_for", lambda p, s: "h5")

    resp = prototype_preview.mobile_preview("prt_1", request=dummy, session=dummy)
    html = bytes(resp.body).decode("utf-8")
    assert 'id="mobileShell" class="mobile-shell" data-variant="h5"' in html
    assert '.mobile-shell[data-variant="h5"] .shell-statusbar' in html
    assert '.mobile-shell:not([data-variant="miniapp"]) .wechat-capsule' in html


def test_mobile_nav_items_compact_tab_labels_and_theme_css_accent(tmp_path: Path) -> None:
    pages_dir = tmp_path / "pages"
    pages_dir.mkdir(parents=True)
    (pages_dir / "theme.css").write_text(
        ":root{--color-primary:#E3A32F;--color-primary-deep:#B97A12;--color-primary-soft:#FCF0D6;}",
        encoding="utf-8",
    )
    prefs = prototype_preview.preview_helpers.project_theme_preferences(tmp_path)
    assert prefs["theme"]["accentHex"] == "#B97A12"
    assert prefs["theme"]["accentSoftHex"] == "#FCF0D6"

    nav_items = prototype_preview.preview_helpers.build_mobile_nav_items(
        {
            "routes": [
                {"id": "M01", "title": "鸡蛋价格首页", "path": "./pages/mobile/m01.html"},
                {
                    "id": "M02",
                    "title": "价格生效与门店口径提示",
                    "path": "./pages/mobile/notice.html",
                },
                {"id": "M03", "title": "门店信息", "path": "./pages/mobile/m03.html"},
                {
                    "id": "M04",
                    "title": "客户订单记录列表",
                    "tabLabel": "订单",
                    "path": "./pages/mobile/m04.html",
                },
            ]
        }
    )
    assert [item["tabLabel"] for item in nav_items] == ["首页", "价格说明", "门店信息", "订单"]
