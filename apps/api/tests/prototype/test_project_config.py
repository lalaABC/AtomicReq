"""回归测试：覆盖 config.js 解析、导航一致性、路径校验。

这些测试针对的都是曾经真实出过的问题：
- 用括号切片解析 JS 字面量，导致再生成时旧路由被静默丢弃；
- 预览器与后台外壳对 navHidden 的处理不一致。

运行：.venv/bin/python -m pytest tests -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.prototype.core import project_config as pc  # noqa: E402
from app.prototype.core import workspace as ws  # noqa: E402


@pytest.fixture()
def workspace(tmp_path):
    """把越界校验的根（本项目目录）指向临时目录，避免测试污染真实产物。"""
    return tmp_path.resolve()


def write_config(root: Path, rel: str, text: str) -> Path:
    path = root / rel / "config.js"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------- config.js 解析


def test_parse_plain_json_config(workspace):
    path = (
        write_config(
            workspace,
            "u/p",
            json.dumps({"project": {"name": "p"}, "routes": [{"id": "A01", "title": "首页"}]}),
        ).parent
        / "config.js"
    )
    # 补上赋值语句
    path.write_text(
        "window.prototypeConfig = " + path.read_text(encoding="utf-8") + ";\n", encoding="utf-8"
    )
    assert len(pc.read_routes(path)) == 1


def test_parse_js_literal_config(workspace):
    """单引号 + 无引号键 + 尾逗号 —— 早期实现会在这里静默返回空。"""
    path = write_config(
        workspace,
        "u/p",
        """window.prototypeConfig = {
  project: { name: '项目', version: 'v1.0' },
  routes: [
    { id: 'A01', title: '首页', path: './pages/admin/a01.html', channel: 'admin', },
  ],
};
""",
    )
    routes = pc.read_routes(path)
    assert [r["id"] for r in routes] == ["A01"]


def test_parse_with_comments(workspace):
    path = write_config(
        workspace,
        "u/p",
        """// 生成器产物
window.prototypeConfig = {
  /* 路由 */
  routes: [ { id: 'A01', title: '首页' } ],
};
""",
    )
    assert len(pc.read_routes(path)) == 1


def test_missing_config_returns_empty(workspace):
    assert pc.read_routes(workspace / "nope" / "config.js") == []
    assert pc.parse_config_js(workspace / "nope" / "config.js") == {}


def test_broken_config_does_not_raise(workspace):
    path = write_config(workspace, "u/p", "window.prototypeConfig = {{{;")
    assert pc.read_routes(path) == []


def test_write_page_keeps_existing_routes(run_context):
    """增量写页时旧路由必须保留：防止丢路由回归。"""
    from app.prototype import agent_bridge

    write_config(
        run_context,
        "",
        """window.prototypeConfig = {
  routes: [ { id: 'A01', title: '旧页面', path: './pages/admin/a01.html', """
        """channel: 'admin', module: '运营', }, ],
};
""",
    )

    result = agent_bridge.dispatch(
        {
            "action": "write_page",
            "planApproved": True,
            "id": "A02",
            "title": "新页面",
            "module": "运营",
            "html": '<main data-region="data-table"><table><tr><td>1</td></tr></table></main>',
        }
    )
    assert result["ok"], result
    ids = [r["id"] for r in pc.read_routes(run_context / "config.js")]
    assert "A01" in ids and "A02" in ids


def test_write_page_rejected_without_approval(run_context):
    """服务端强制审批：未带 planApproved 的写入必须被拒绝，且不落盘。"""
    from app.prototype import agent_bridge

    result = agent_bridge.dispatch(
        {
            "action": "write_page",
            "id": "A01",
            "title": "首页",
            "module": "运营",
            "html": '<main data-region="main">首页</main>',
        }
    )
    assert result["ok"] is False
    assert "planApproved" in result["error"]
    assert not (run_context / "config.js").exists()


# ---------------------------------------------------------------- 导航一致性


def _config_with_hidden():
    return {
        "routes": [
            {
                "id": "A00",
                "title": "登录页",
                "path": "./pages/admin/a00.html",
                "channel": "admin",
                "module": "系统",
                "navHidden": True,
            },
            {
                "id": "A01",
                "title": "数据概览",
                "path": "./pages/admin/a01.html",
                "channel": "admin",
                "module": "运营",
            },
        ]
    }


def test_nav_hidden_excluded_from_groups():
    groups = pc.build_nav_groups(_config_with_hidden())
    titles = [i["title"] for g in groups for i in g["items"]]
    assert "登录页" not in titles
    assert "数据概览" in titles


def test_nav_hidden_via_flag_false():
    cfg = {
        "routes": [
            {
                "id": "A01",
                "title": "登录",
                "path": "./pages/admin/a01.html",
                "channel": "admin",
                "module": "系统",
                "nav": False,
            }
        ]
    }
    assert pc.build_nav_groups(cfg) == []


def test_module_order_preserved():
    cfg = {
        "routes": [
            {
                "id": "A01",
                "title": "一",
                "path": "./pages/admin/a01.html",
                "channel": "admin",
                "module": "乙组",
            },
            {
                "id": "A02",
                "title": "二",
                "path": "./pages/admin/a02.html",
                "channel": "admin",
                "module": "甲组",
            },
        ]
    }
    group_ids = [g["id"] for g in pc.build_nav_groups(cfg)]
    assert group_ids == ["乙组", "甲组"]


def test_single_page_group_collapses():
    cfg = {
        "routes": [
            {
                "id": "A01",
                "title": "唯一页",
                "path": "./pages/admin/a01.html",
                "channel": "admin",
                "module": "独立模块",
            }
        ]
    }
    groups = pc.build_nav_groups(cfg)
    assert len(groups) == 1
    assert groups[0]["title"] == "唯一页"


def test_mobile_excluded_from_admin_nav():
    cfg = {
        "routes": [
            {
                "id": "A01",
                "title": "概览",
                "path": "./pages/admin/a01.html",
                "channel": "admin",
                "module": "运营",
            },
            {
                "id": "M01",
                "title": "首页",
                "path": "./pages/mobile/m01.html",
                "channel": "mobile",
                "module": "移动",
            },
        ]
    }
    ids = [i["id"] for g in pc.build_nav_groups(cfg) for i in g["items"]]
    assert ids == ["A01"]


def test_custom_nav_page_ids_expands():
    cfg = {
        "routes": [
            {
                "id": "A01",
                "title": "概览",
                "path": "./pages/admin/a01.html",
                "channel": "admin",
                "module": "运营",
            },
            {
                "id": "A02",
                "title": "详情",
                "path": "./pages/admin/a02.html",
                "channel": "admin",
                "module": "运营",
            },
        ],
        "nav": [{"id": "g1", "title": "业务", "pageIds": ["A01", "A02"]}],
    }
    groups = pc.build_nav_groups(cfg)
    assert groups[0]["title"] == "业务"
    assert [i["id"] for i in groups[0]["items"]] == ["A01", "A02"]


# ---------------------------------------------------------------- 路径与 slug


def test_resolve_rejects_escape(workspace):
    for bad in ("../etc", "u/../../etc", "/etc/passwd", "."):
        with pytest.raises(ws.PathError):
            ws.resolve_in_project(workspace, bad)


def test_resolve_rejects_empty(workspace):
    with pytest.raises(ws.PathError):
        ws.resolve_in_project(workspace, "")


def test_resolve_accepts_nested(workspace):
    assert ws.resolve_in_project(workspace, "u/p") == (workspace / "u" / "p").resolve()


def test_page_slug_prefers_route():
    assert pc.page_slug({"id": "A03", "route": "/order-detail"}) == "order-detail"
    assert pc.page_slug({"id": "A03"}) == "a03"


# ---------------------------------------------------------------- 页面计数


def test_count_pages_routes_format():
    cfg = {"routes": [{"id": "A01"}, {"id": "A02"}]}
    assert pc.count_pages(cfg) == 2


def test_count_pages_legacy_modules_format():
    """旧版 modules 写法也要能统计，否则 list_projects 会显示 0 页。"""
    cfg = {"modules": [{"id": "m", "pages": [{"id": "M01"}, {"id": "M02"}]}]}
    assert pc.count_pages(cfg) == 2


def test_count_pages_empty():
    assert pc.count_pages({}) == 0
