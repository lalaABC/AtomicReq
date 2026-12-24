"""Secondary granularities used by the mindmap and dense list.

These views are deliberately smaller than the Word document: the mindmap only
contains names and aggregate counts, while the list carries one dense business
row per requirement.  They are kept separate from the preview payload so a
Word preview request only builds the document it actually renders.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from app.services.project_document.constants import ExportAudience
from app.services.project_document.fields import _brief


def _mindmap_view(project: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    modules: OrderedDict[str, OrderedDict[str, list[dict[str, Any]]]] = OrderedDict()
    for item in items:
        modules.setdefault(item["level1"], OrderedDict()).setdefault(item["level2"], []).append(
            item
        )
    children = []
    for module_name, groups in modules.items():
        module_count = sum(len(rows) for rows in groups.values())
        group_nodes = []
        for group_name, rows in groups.items():
            group_nodes.append(
                {
                    "id": f"grp:{module_name}/{group_name}",
                    "kind": "group",
                    "label": group_name,
                    "count": len(rows),
                    "children": [
                        {
                            "id": f"feat:{row['id']}",
                            "kind": "feature",
                            "label": row["name"],
                        }
                        for row in rows
                    ],
                }
            )
        children.append(
            {
                "id": f"mod:{module_name}",
                "kind": "module",
                "label": module_name,
                "count": module_count,
                "children": group_nodes,
            }
        )
    return {
        "id": "root",
        "kind": "root",
        "label": project["name"],
        "count": len(items),
        "children": children,
    }


def _list_row(item: dict[str, Any], audience: ExportAudience) -> dict[str, Any]:
    brief = _brief(item["description"], item["statement"])
    row: dict[str, Any] = {
        "id": item["id"],
        "code": item["code"],
        "name": item["name"],
        "level1": item["level1"],
        "level2": item["level2"],
        "brief": brief,
        "roles": item["roles"],
        "terminals": item["terminals"],
        "status": item["status"],
        "priority": item["priority"],
    }
    if audience == "internal":
        row["source_label"] = item["origin_label"]
        row["hours"] = item["hours"]
        row["days"] = item["days"]
        row["hours_by_role"] = item["estimate"]
    return row


def build_scope_views(ctx: dict[str, Any], audience: ExportAudience) -> dict[str, Any]:
    """只投影实时更新的导图和功能清单。"""
    return {
        "mindmap": _mindmap_view(ctx["project"], ctx["included"]),
        "list": [_list_row(item, audience) for item in ctx["included"]],
    }
