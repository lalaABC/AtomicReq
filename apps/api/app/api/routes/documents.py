from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.api.deps import SessionDep
from app.core.actor import ActorDep
from app.schemas.atom import ExportRequest
from app.services import doc_service, doc_service_export, export_service
from app.services.doc_service_export import export

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("/{document_version_id}")
def get_document(document_version_id: str, session: SessionDep, actor: ActorDep):
    return doc_service.get_document(session, document_version_id, actor)


@router.post("/{document_version_id}/export")
def export_document(
    document_version_id: str, payload: ExportRequest, session: SessionDep, actor: ActorDep
):
    job = export(
        session,
        actor,
        document_version_id,
        format=payload.format,
        purpose=payload.purpose,
    )
    return export_service.export_summary(job)


@router.get("/{document_version_id}/exports")
def list_exports(document_version_id: str, session: SessionDep, actor: ActorDep):
    rows = doc_service_export.list_exports(session, document_version_id, actor)
    return [export_service.export_summary(row) for row in rows]


@router.get("/exports/{export_id}/download")
def download_export(export_id: str, session: SessionDep, actor: ActorDep):
    job, _ = export_service.export_job_context(session, export_id, actor)
    target = export_service.export_file_path(job)
    return FileResponse(target, filename=target.name)
