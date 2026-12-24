import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.deps import SessionDep
from app.api.routes.projects_access import project_access
from app.core.actor import ActorDep
from app.schemas.atom import DocumentAssembleRequest, DocumentGenerateRequest
from app.services import ai_document_jobs, doc_service

router = APIRouter()


@router.post("/{project_id}/documents/assemble", dependencies=[Depends(project_access)])
def assemble_document(
    project_id: str, payload: DocumentAssembleRequest, session: SessionDep, actor: ActorDep
):
    doc_version = doc_service.assemble(session, actor, project_id, **payload.model_dump())
    return doc_service.assembly_result(doc_version)


@router.post(
    "/{project_id}/documents/generate", status_code=202, dependencies=[Depends(project_access)]
)
def generate_document(
    project_id: str, payload: DocumentGenerateRequest, session: SessionDep, actor: ActorDep
):
    return ai_document_jobs.enqueue(session, actor, project_id, **payload.model_dump())


@router.get("/{project_id}/documents/stream", dependencies=[Depends(project_access)])
async def stream_document_progress(project_id: str):
    """通过 SSE 实时推送文档生成进度（各受众撰写/校验/重试/完成）。"""

    async def event_stream() -> AsyncIterator[str]:
        last_key = ""
        for _ in range(360):
            snap = ai_document_jobs.get_progress(project_id)
            if snap is None:
                yield "event: idle\ndata: {}\n\n"
                return
            payload = json.dumps(snap, ensure_ascii=False)
            if payload != last_key:
                last_key = payload
                event_name = (
                    "done"
                    if snap["status"] == "ready"
                    else "failed"
                    if snap["status"] == "failed"
                    else "progress"
                )
                yield f"event: {event_name}\ndata: {payload}\n\n"
                if snap["status"] in ("ready", "failed"):
                    return
            await asyncio.sleep(0.5)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
