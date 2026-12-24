"""导出文件的定位与下载，按导出任务 id 走项目访问校验。"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlmodel import Session

from app.core.actor import Actor
from app.core.errors import bad_request, not_found
from app.models import DocumentManifest, DocumentVersion, ExportJob, Project
from app.prototype import paths as artifact_paths

logger = logging.getLogger(__name__)


def mark_export_failed(job: ExportJob, exc: Exception) -> None:
    """失败原文只留库和服务端日志；对外接口统一回固定文案。"""
    logger.exception("导出任务 %s 生成失败", job.id)
    job.status = "failed"
    job.error = str(exc)
    job.finished_at = datetime.now(UTC)


def checked_target(target: Path) -> Path:
    """导出目标必须落在数据根内；越出直接 400，绝不写盘。"""
    resolved = target.resolve()
    if not resolved.is_relative_to(artifact_paths.DATA_ROOT):
        raise bad_request("EXPORT_PATH_INVALID", "导出文件路径越出数据根")
    return resolved


def contract_attachment_target(export_dir: Path, version: int) -> Path:
    """合同技术附件文件名固定格式；目标仍在数据根内。"""
    return checked_target(export_dir / f"合同技术附件-R{version}-{uuid4().hex}.docx")


def export_job_context(session: Session, export_id: str, actor: Actor) -> tuple[ExportJob, Project]:
    """取导出任务及其所属项目；不可见的项目一律 404。"""
    job = session.get(ExportJob, export_id)
    if job is None or job.tenant_id != actor.tenant_id:
        raise not_found("export_job", export_id)
    doc_version = session.get(DocumentVersion, job.document_version_id)
    manifest = session.get(DocumentManifest, doc_version.manifest_id) if doc_version else None
    project = session.get(Project, manifest.project_id) if manifest else None
    if manifest is None or project is None or manifest.tenant_id != actor.tenant_id:
        raise not_found("export_job", export_id)
    from app.services import project_service

    project_service.require_project_access(session, project.id, actor)
    return job, project


def _relative_file_path(job: ExportJob) -> str | None:
    """库值只允许相对数据根；历史绝对路径不向外暴露。"""
    if not job.file_path or Path(job.file_path).is_absolute():
        return None
    try:
        artifact_paths.resolve_data_path(job.file_path)
    except ValueError:
        return None
    return job.file_path


EXPORT_FAILED_MESSAGE = "导出失败，详见服务端日志"


def export_summary(job: ExportJob) -> dict:
    """只回相对路径与下载地址，不暴露服务器目录结构和内部异常。"""
    return {
        "id": job.id,
        "format": job.format,
        "status": job.status,
        "file_path": _relative_file_path(job),
        "available": export_file_available(job),
        "download_url": f"/api/v1/documents/exports/{job.id}/download",
        "error": EXPORT_FAILED_MESSAGE if job.status == "failed" else None,
        "created_at": job.created_at,
    }


def export_file_available(job: ExportJob) -> bool:
    """库里有记录但磁盘缺文件（历史记录未迁移等）时不给下载入口。"""
    if not job.file_path:
        return False
    try:
        return artifact_paths.resolve_data_path(job.file_path).is_file()
    except ValueError:
        return False


def export_file_path(job: ExportJob) -> Path:
    """导出文件在磁盘上的位置；库里只存相对数据根的路径。"""
    if not job.file_path:
        raise not_found("export_file", job.id)
    try:
        target = artifact_paths.resolve_data_path(job.file_path)
    except ValueError:
        raise not_found("export_file", job.id) from None
    if not target.is_file():
        raise not_found("export_file", job.id)
    return target
