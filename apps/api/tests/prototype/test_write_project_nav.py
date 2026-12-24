"""回归测试：并发写页后通过 finalize_config 按序汇总 config.js 与 navHidden。"""

from __future__ import annotations

from app.prototype import agent_bridge
from app.prototype.core import project_config as pc


def test_finalize_config_preserves_page_order_and_nav_hidden(run_context):

    # 模拟并发写页：先写 A02，再写 A00（登录页 navHidden=True），再写 C01（大屏）
    routes = []
    for item in (
        {"id": "A02", "title": "订单列表", "module": "订单", "navHidden": False},
        {"id": "A00", "title": "系统登录", "module": "系统", "navHidden": True},
        {"id": "C01", "title": "运营大屏", "module": "指挥中心", "navHidden": False},
    ):
        res = agent_bridge.dispatch(
            {
                "action": "write_page",
                "planApproved": True,
                "updateConfig": False,
                "html": '<main data-region="main">内容</main>',
                **item,
            }
        )
        assert res["ok"], res
        routes.append(res["data"]["route"])

    finalized = agent_bridge.dispatch(
        {
            "action": "finalize_config",
            "name": "测试原型",
            "routes": routes,
            "pageOrder": ["A00", "A02", "C01"],
            "planApproved": True,
        }
    )
    assert finalized["ok"], finalized
    cfg = pc.parse_config_js(run_context / "config.js")
    assert [r["id"] for r in cfg["routes"]] == ["A00", "A02", "C01"]
    assert cfg["routes"][0].get("navHidden") is True
    assert cfg["routes"][2]["channel"] == "screen"
    nav_ids = [item["id"] for g in pc.build_nav_groups(cfg) for item in g["items"]]
    assert "A00" not in nav_ids
    assert "A02" in nav_ids
