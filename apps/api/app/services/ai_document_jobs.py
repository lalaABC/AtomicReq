"""后台生成文档。原型发布已经完成，撰写和校验失败只影响本次文档。"""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.db import engine
from app.core.rls_context import bind_tenant, tenant_scope
from app.models import DocumentManifest, DocumentVersion, Tenant
from app.services import audit_service, project_service
from app.services.ai_document_versions import AUDIENCES, Source, reserve
from app.services.ai_document_writer import write_document
from app.services.common import canonical_hash

logger = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="document")
INTERRUPTED_ERROR = "后台服务已重启，上次文档生成已中断，请重新生成。"
type Data = dict[str, Any]

_progress_lock = threading.Lock()
_progress_by_project: dict[str, Data] = {}


def _set_progress(
    project_id: str,
    manifest_id: str,
    *,
    status: str | None = None,
    audience: str | None = None,
    stage: str | None = None,
    message: str | None = None,
    error: str | None = None,
) -> None:
    with _progress_lock:
        current = _progress_by_project.get(project_id)
        if not current or current.get("manifest_id") != manifest_id:
            current = {
                "manifest_id": manifest_id,
                "status": "generating",
                "audiences": {
                    "customer": {"stage": "queued", "message": "客户交付版排队中…"},
                    "internal": {"stage": "queued", "message": "内部评审版排队中…"},
                },
                "error": "",
                "updated_at": time.time(),
            }
            _progress_by_project[project_id] = current
        if status is not None:
            current["status"] = status
        if error is not None:
            current["error"] = error
        if audience and message:
            current["audiences"][audience] = {
                "stage": stage or "writing",
                "message": message,
            }
        current["updated_at"] = time.time()


def get_progress(project_id: str) -> Data | None:
    with _progress_lock:
        snap = _progress_by_project.get(project_id)
        if not snap:
            return None
        return {
            "manifest_id": snap["manifest_id"],
            "status": snap["status"],
            "audiences": {k: dict(v) for k, v in snap["audiences"].items()},
            "error": snap["error"],
            "updated_at": snap["updated_at"],
        }


def _finish(
    session: Session,
    actor: Actor,
    project_id: str,
    manifest_id: str,
    documents: dict[str, Data],
    error: str,
) -> None:
    """同一来源的两个受众一起提交，不发布只有一版的半成品。"""
    manifest = session.exec(
        select(DocumentManifest)
        .where(
            col(DocumentManifest.tenant_id) == actor.tenant_id,
            col(DocumentManifest.project_id) == project_id,
            col(DocumentManifest.id) == manifest_id,
        )
        .with_for_update()
    ).one()
    if manifest.status != "generating":
        return
    versions = session.exec(
        select(DocumentVersion).where(
            col(DocumentVersion.manifest_id) == manifest_id,
            col(DocumentVersion.tenant_id) == actor.tenant_id,
        )
    ).all()
    if len(versions) != 2 or {v.rendered["audience"] for v in versions} != set(AUDIENCES):
        raise ValueError("文档归档缺少受众版本")
    for row in versions:
        if error:
            row.rendered = {**row.rendered, "error": error}
            row.status = "failed"
        else:
            document = documents[row.rendered["audience"]]
            row.rendered = {
                **row.rendered,
                "document": document,
                "has_conflicts": any(d.get("conflicts") for d in documents.values()),
            }
            row.markdown = document["copy_text"]
            row.status = row.rendered["phase"]
        row.content_hash = canonical_hash(row.rendered)
        session.add(row)
    manifest.status = "failed" if error else "assembled"
    session.add(manifest)
    audit_service.record(
        session,
        actor,
        object_type="document_manifest",
        object_id=manifest_id,
        action="generation_failed" if error else "generated",
        after={"project_id": project_id, "versions": [v.id for v in versions]},
    )
    session.commit()


def _write_audience(
    tenant_id: str,
    project_id: str,
    manifest_id: str,
    audience: str,
    payload: Data,
    phase: str,
    extra_instruction: str | None = None,
) -> Data:
    def _on_progress(stage: str, message: str) -> None:
        _set_progress(project_id, manifest_id, audience=audience, stage=stage, message=message)

    with tenant_scope(tenant_id):
        cleaned_extra = str(extra_instruction or "").strip()
        effective_payload = (
            {**payload, "extraInstruction": cleaned_extra} if cleaned_extra else payload
        )
        return write_document(effective_payload, phase, on_progress=_on_progress)


def _write_both(
    actor: Actor,
    project_id: str,
    manifest_id: str,
    source: Source,
    phase: str,
    extra_instruction: str | None = None,
) -> dict[str, Data]:
    """客户交付版与内部评审版相互独立，并发撰写将等待耗时缩短约一半。"""
    with ThreadPoolExecutor(
        max_workers=len(AUDIENCES), thread_name_prefix="document-audience"
    ) as pool:
        futures = {
            audience: pool.submit(
                _write_audience,
                actor.tenant_id,
                project_id,
                manifest_id,
                audience,
                source.payloads[audience],
                phase,
                extra_instruction,
            )
            for audience in AUDIENCES
        }
        documents: dict[str, Data] = {}
        first_error: Exception | None = None
        for audience, future in futures.items():
            try:
                documents[audience] = future.result()
                _set_progress(
                    project_id,
                    manifest_id,
                    audience=audience,
                    stage="done",
                    message=("内部评审版已完成" if audience == "internal" else "客户交付版已完成"),
                )
            except Exception as exc:
                _set_progress(
                    project_id,
                    manifest_id,
                    audience=audience,
                    stage="failed",
                    message=str(exc)[:180],
                )
                if first_error is None or (
                    not isinstance(first_error, ValueError) and isinstance(exc, ValueError)
                ):
                    first_error = exc
        if first_error is not None:
            raise first_error
        return documents


def _generate(
    actor: Actor,
    project_id: str,
    manifest_id: str,
    source: Source,
    phase: str,
    extra_instruction: str | None = None,
) -> None:
    _set_progress(project_id, manifest_id, status="generating", error="")
    with tenant_scope(actor.tenant_id):
        try:
            with Session(engine) as session:
                project_service.require_project_access(session, project_id, actor)
            documents = _write_both(
                actor, project_id, manifest_id, source, phase, extra_instruction
            )
            with Session(engine) as session:
                _finish(session, actor, project_id, manifest_id, documents, "")
            _set_progress(project_id, manifest_id, status="ready", error="")
        except Exception as exc:
            logger.warning("需求文档生成失败 %s %s %s", manifest_id, type(exc).__name__, exc)
            message = (
                str(exc)[:280] if isinstance(exc, ValueError) else "文档撰写未能完成，请重试。"
            )
            _set_progress(project_id, manifest_id, status="failed", error=message)
            try:
                with Session(engine) as session:
                    _finish(session, actor, project_id, manifest_id, {}, message)
            except Exception:
                logger.exception("需求文档失败状态回写异常 %s", manifest_id)


def recover_interrupted_jobs(session: Session) -> int:
    """服务启动时将上次进程中断遗留的 generating 任务立即标记为失败，免去 15 分钟等待。"""
    tenant_ids = session.exec(select(col(Tenant.id))).all()
    recovered = 0
    for tenant_id in tenant_ids:
        bind_tenant(session, tenant_id)
        manifests = session.exec(
            select(DocumentManifest).where(
                col(DocumentManifest.tenant_id) == tenant_id,
                col(DocumentManifest.status) == "generating",
            )
        ).all()
        if not manifests:
            session.rollback()
            continue
        manifest_ids = [m.id for m in manifests]
        versions = session.exec(
            select(DocumentVersion).where(
                col(DocumentVersion.tenant_id) == tenant_id,
                col(DocumentVersion.manifest_id).in_(manifest_ids),
            )
        ).all()
        for row in versions:
            if row.status == "generating":
                row.rendered = {**row.rendered, "error": INTERRUPTED_ERROR}
                row.status = "failed"
                row.content_hash = canonical_hash(row.rendered)
                session.add(row)
        for manifest in manifests:
            manifest.status = "failed"
            session.add(manifest)
        session.commit()
        recovered += len(manifests)
    if recovered:
        logger.info("已恢复 %d 条因服务重启中断的文档生成任务", recovered)
    return recovered


def enqueue(
    session: Session,
    actor: Actor,
    project_id: str,
    *,
    phase: str = "draft",
    source_hash: str | None = None,
    confirmed: bool = False,
    automatic: bool = False,
    extra_instruction: str | None = None,
) -> Data:
    result, source = reserve(
        session,
        actor,
        project_id,
        phase=phase,
        source_hash=source_hash,
        confirmed=confirmed,
        automatic=automatic,
    )
    if source:
        try:
            _pool.submit(
                _generate,
                actor,
                project_id,
                result["manifest_id"],
                source,
                phase,
                extra_instruction,
            )
        except RuntimeError:
            _finish(
                session,
                actor,
                project_id,
                result["manifest_id"],
                {},
                "后台服务正在重启，请稍后重试。",
            )
            raise
    return result


def after_prototype_published(session: Session, actor: Actor, project_id: str) -> None:
    # 先登记后投递，客户端关闭不会中止撰写。已有初稿的局部改图只触发过期提示。
    try:
        enqueue(session, actor, project_id, automatic=True)
    except Exception as exc:
        session.rollback()
        logger.warning("原型已发布，文档初稿未能登记 %s %s", project_id, type(exc).__name__)
