"""需求文档只读预览，项目资料仅用于判断归档是否仍可交付。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session

from app.core.actor import Actor
from app.services.project_document.constants import ExportAudience


def preview_project_scope(
    session: Session,
    actor: Actor,
    project_id: str,
    *,
    audience: ExportAudience = "customer",
    version_id: str | None = None,
) -> dict[str, Any]:
    from app.services import ai_document_versions as versions

    source = versions.current_source(session, actor, project_id)
    rows = versions.history(session, actor, project_id, audience)
    state = versions.generation_state(source, actor, rows, version_id)
    document = versions.read_version(session, actor, state)
    if document:
        document = {key: document[key] for key in ("title", "subtitle", "sections", "copy_text")}
    ctx = source.context
    project = ctx["project"]
    return {
        "audience": audience,
        "audience_label": "客户交付版" if audience == "customer" else "内部评审版",
        "generation": state,
        "status_label": ctx["status_label"],
        "version_label": f"R{project['revision']}",
        "project": {
            "id": project["id"],
            "code": project["code"],
            "name": project["name"],
            "customer_name": project.get("customer_name"),
            "industry": project.get("industry"),
            "region": project.get("region"),
            "endpoints": project.get("endpoints") or [],
            "revision": project["revision"],
            "revision_locked": project["revision_locked"],
            "included_count": project["included_count"],
            "excluded_count": project["excluded_count"],
            "total_hours": project["total_hours"],
            "total_days": project["total_days"],
            "owner_name": (project.get("owner_name") if audience == "internal" else None),
            "stage": project.get("stage") if audience == "internal" else None,
            "approved_hash": (project.get("approved_hash") if audience == "internal" else None),
        },
        "views": {"document": document},
    }
