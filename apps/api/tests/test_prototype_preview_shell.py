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
    assert 'class="shell-statusbar"' in html
    assert 'class="shell-dynamic-island"' in html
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


def test_mobile_nav_items_sort_like_native_app_tabbar() -> None:
    nav_items = prototype_preview.preview_helpers.build_mobile_nav_items(
        {
            "routes": [
                {
                    "id": "M00",
                    "title": "登录",
                    "path": "./pages/mobile/m00.html",
                    "navHidden": True,
                },
                {"id": "M01", "title": "风险测评", "path": "./pages/mobile/m01.html"},
                {"id": "M02", "title": "个人中心", "path": "./pages/mobile/m02.html"},
                {"id": "M03", "title": "建议维护", "path": "./pages/mobile/m03.html"},
                {"id": "M04", "title": "首页", "path": "./pages/mobile/m04.html"},
                {"id": "M05", "title": "建议列表", "path": "./pages/mobile/m05.html"},
            ]
        }
    )
    assert [item["id"] for item in nav_items] == ["M00", "M04", "M05", "M01", "M03", "M02"]
    assert [item["tabLabel"] for item in nav_items if not item["navHidden"]] == [
        "首页",
        "建议列表",
        "风险测评",
        "建议维护",
        "个人中心",
    ]


def test_mobile_nav_items_respect_explicit_tab_order() -> None:
    nav_items = prototype_preview.preview_helpers.build_mobile_nav_items(
        {
            "routes": [
                {"id": "M01", "title": "我的", "tabOrder": 3, "path": "./pages/mobile/m01.html"},
                {
                    "id": "M02",
                    "title": "发现",
                    "tabOrder": 2,
                    "tabLabel": "发现",
                    "path": "./pages/mobile/m02.html",
                },
                {"id": "M03", "title": "首页", "tabOrder": 1, "path": "./pages/mobile/m03.html"},
            ]
        }
    )
    assert [item["id"] for item in nav_items] == ["M03", "M02", "M01"]


def test_plan_instruction_injects_package_context_and_endpoints() -> None:
    from app.services import prototype_agent_command

    proto: Any = cast(Any, SimpleNamespace(name="投研助手原型"))
    run: Any = cast(
        Any,
        SimpleNamespace(
            plan={
                "prompt": "生成移动端与后台规划",
                "packageContext": {
                    "industry": "金融投研",
                    "endpoints": ["微信小程序", "PC Web 管理后台"],
                    "modules": ["投研建议", "账户中心"],
                    "requirements": [
                        {
                            "name": "建议列表",
                            "module": "投研建议",
                            "terminal": "mobile",
                            "fields": ["代码", "目标价"],
                            "actions": ["筛选"],
                            "states": ["看多", "看空"],
                        }
                    ],
                    "rules": [{"code": "RL-001", "name": "风险披露"}],
                    "processes": [{"code": "FL-001", "name": "建议发布流程"}],
                    "documents": [{"name": "软件需求规格说明书"}],
                },
            }
        ),
    )
    text = prototype_agent_command._plan_instruction(proto, run)
    assert "投研助手原型" in text
    assert "已选终端：微信小程序、PC Web 管理后台" in text
    assert "建议列表[投研建议/mobile]" in text
    assert "RL-001 风险披露" in text
    assert "FL-001 建议发布流程" in text
    assert "关联需求文档：软件需求规格说明书" in text
