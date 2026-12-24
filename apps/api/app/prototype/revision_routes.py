"""维护 config.js 中单个页面的路由元信息。"""

from __future__ import annotations


def update_revision_route(
    routes: list[dict], page_id: str, page: dict, channel: str, subdir: str, filename: str
) -> None:
    """改写或追加一条路由，保持 config.js 与重绘后的页面一致。"""
    for route in routes:
        if route.get("id") == page_id:
            route.update(
                {
                    "title": page.get("name") or page.get("title") or page_id,
                    "path": f"./pages/{subdir}/{filename}",
                    "channel": channel,
                    "module": page.get("module", route.get("module", "")),
                }
            )
            return
    routes.append(
        {
            "id": page_id,
            "title": page.get("name") or page.get("title") or page_id,
            "path": f"./pages/{subdir}/{filename}",
            "channel": channel,
            "module": page.get("module", ""),
        }
    )
