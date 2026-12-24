"""显式归档用指定版本撰写内部文档，不把后来改过的原型拼回历史基线。"""

from typing import Any

from fastapi import HTTPException
from sqlmodel import Session

from app.core.actor import Actor
from app.core.errors import forbidden
from app.services import project_flow_service
from app.services.ai_document_prototype import latest_ready_prototype
from app.services.ai_document_writer import write_document
from app.services.ai_requirement_document_memory import confirmed_project_memories
from app.services.ai_requirement_document_source import build_document_payload
from app.services.doc_assembly import archived_context


def write_archive(
    rendered: dict[str, Any], session: Session, actor: Actor, project_id: str
) -> None:
    if not actor.has_permission("scope.edit"):
        raise forbidden("DOCUMENT_GENERATE_FORBIDDEN", "当前账号无权撰写项目方案。")
    ctx = archived_context(rendered, session=session, tenant_id=actor.tenant_id)
    prototype = None
    if not rendered.get("baseline"):
        prototype = latest_ready_prototype(session, actor, project_id)
        ctx["memories"] = confirmed_project_memories(session, actor, project_id)
        ctx["flows"] = project_flow_service.list_flows(session, actor, project_id)
    payload = build_document_payload(ctx, prototype, "internal")
    rendered["source"] = payload
    rendered["source_hash"] = payload["sourceHash"]
    session.commit()
    try:
        rendered["document"] = write_document(payload, "draft")
    except ValueError as exc:
        raise HTTPException(
            status_code=502, detail={"code": "DOCUMENT_GENERATION_FAILED", "message": str(exc)}
        ) from exc
