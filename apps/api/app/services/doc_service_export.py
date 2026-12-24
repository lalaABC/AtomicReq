import re
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, not_found
from app.models import (
    DocumentManifest,
    DocumentTemplate,
    DocumentVersion,
    ExportJob,
    Project,
)
from app.prototype import paths
from app.services import audit_service, export_service, project_service
from app.services.common import canonical_hash, canonical_json
from app.services.doc_export_files import write_docx, write_xlsx
from app.services.doc_service_render import render_markdown

_UNSAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_filename_part(value: str) -> str:
    """文件名片段白名单清洗：只留字母数字点划线下划线，去掉 .. 。"""
    cleaned = _UNSAFE_FILENAME.sub("-", str(value)).replace("..", "-").strip(".-")
    return cleaned or "x"


def _export_target(export_dir: Path, parts: tuple[str, ...], format: str) -> Path:
    filename = "-".join(_safe_filename_part(part) for part in parts) + f".{format}"
    target = (export_dir / filename).resolve()
    if not target.is_relative_to(paths.DATA_ROOT):
        raise bad_request("EXPORT_PATH_INVALID", "导出文件路径越出数据根")
    return target


def _require_exportable(version: DocumentVersion) -> None:
    if version.status in ("failed", "generating"):
        raise bad_request("DOCUMENT_NOT_GENERATED", "文档尚未生成成功。")
    if "document" in version.rendered and (
        canonical_hash(version.rendered) != version.content_hash
        or version.rendered["document"]["copy_text"] != version.markdown
    ):
        raise bad_request("DOCUMENT_HASH_INVALID", "归档文档正文与记录不一致。")


def export(
    session: Session,
    actor: Actor,
    document_version_id: str,
    *,
    format: str = "docx",
    purpose: str = "delivery",
) -> ExportJob:
    doc_version = session.get(DocumentVersion, document_version_id)
    if doc_version is None or doc_version.tenant_id != actor.tenant_id:
        raise not_found("document_version", document_version_id)
    if format not in {"md", "docx", "xlsx", "json"}:
        raise bad_request("UNSUPPORTED_FORMAT", f"Format not supported in phase 1: {format}")
    manifest = session.get(DocumentManifest, doc_version.manifest_id)
    if manifest is None or manifest.tenant_id != actor.tenant_id:
        raise not_found("document_manifest", doc_version.manifest_id)
    project = session.get(Project, manifest.project_id)
    template = session.get(DocumentTemplate, manifest.template_id)
    if project is None or project.tenant_id != actor.tenant_id or template is None:
        raise not_found("document_context", doc_version.manifest_id)
    project_service.require_project_access(session, project.id, actor)

    _require_exportable(doc_version)
    export_dir = paths.exports_dir(actor.tenant_id, project.id)
    export_dir.mkdir(parents=True, exist_ok=True)
    target = _export_target(
        export_dir,
        (project.code, template.key, doc_version.content_version, doc_version.id[:8]),
        format,
    )
    job = ExportJob(
        tenant_id=actor.tenant_id,
        document_version_id=doc_version.id,
        format=format,
        purpose=purpose,
        status="processing",
    )
    session.add(job)
    session.flush()

    try:
        if format == "md":
            target.write_text(
                doc_version.markdown or render_markdown(doc_version.rendered), "utf-8"
            )
        elif format == "json":
            target.write_text(canonical_json(doc_version.rendered), "utf-8")
        elif format == "docx":
            write_docx(doc_version.rendered, target)
        elif format == "xlsx":
            write_xlsx(doc_version.rendered, target)
        job.status = "completed"
        job.file_path = paths.data_relative(target)
        job.finished_at = datetime.now(UTC)
    except Exception as exc:  # keep the job record for diagnosis
        export_service.mark_export_failed(job, exc)
        session.add(job)
        session.commit()
        raise

    session.add(job)
    audit_service.record(
        session,
        actor,
        object_type="export_job",
        object_id=job.id,
        action="completed",
        after={"format": format, "path": paths.data_relative(target)},
    )
    session.commit()
    session.refresh(job)
    return job


def list_exports(session: Session, document_version_id: str, actor: Actor) -> list[ExportJob]:
    doc_version = session.get(DocumentVersion, document_version_id)
    if doc_version is None or doc_version.tenant_id != actor.tenant_id:
        raise not_found("document_version", document_version_id)
    manifest = session.get(DocumentManifest, doc_version.manifest_id)
    if manifest is None or manifest.tenant_id != actor.tenant_id:
        raise not_found("document_context", document_version_id)
    project_service.require_project_access(session, manifest.project_id, actor)
    return list(
        session.exec(
            select(ExportJob)
            .where(
                ExportJob.document_version_id == document_version_id,
                ExportJob.tenant_id == actor.tenant_id,
            )
            .order_by(col(ExportJob.created_at).desc())
        ).all()
    )
