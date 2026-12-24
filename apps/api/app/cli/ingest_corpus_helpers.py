"""Single-file ingest helpers for `app.cli.ingest_corpus`."""

from __future__ import annotations

import mimetypes
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from sqlmodel import Session, select

from app.core.actor import Actor
from app.ingest.census import file_sha256
from app.ingest.parsers import PARSEABLE_TYPES, ParseResult, detect_doc_type, parse_file
from app.models import (
    CandidateRequirement,
    Project,
    SourceBlob,
    SourceDocument,
    SourceFragment,
)
from app.prototype import paths
from app.services import audit_service


def is_candidate_path(path: Path, root: Path) -> bool:
    if not path.is_file() or path.name == ".DS_Store":
        return False
    return not any(part.startswith(".") for part in path.relative_to(root).parts)


def corpus_path(path: Path) -> str:
    """原始资料路径统一存相对 CORPUS_ROOT 的写法，换机器仍然可读。"""
    return paths.corpus_relative(path)


def ensure_project(
    session: Session, root: Path, project_code: str, dry_run: bool, actor: Actor
) -> Project | None:
    project = session.exec(
        select(Project).where(Project.tenant_id == actor.tenant_id, Project.code == project_code)
    ).first()
    if dry_run:
        return project
    from app.services.project.creation import ensure_project_memory

    if project is not None:
        return ensure_project_memory(session, actor, project)
    project = Project(
        tenant_id=actor.tenant_id,
        code=project_code,
        name=f"语料导入 · {root.name}",
        source_dir=corpus_path(root),
        stage="archive",
        owner_id=actor.id,
    )
    session.add(project)
    session.flush()
    audit_service.record(
        session,
        actor,
        object_type="project",
        object_id=project.id,
        action="created",
        after={"code": project.code, "source_dir": project.source_dir},
    )
    ensure_project_memory(session, actor, project)
    session.refresh(project)
    return project


def document_exists(session: Session, path: Path, actor: Actor) -> bool:
    return (
        session.exec(
            select(SourceDocument).where(
                SourceDocument.tenant_id == actor.tenant_id,
                SourceDocument.path == corpus_path(path),
            )
        ).first()
        is not None
    )


def ensure_blob(
    session: Session,
    path: Path,
    stat: Any,
    project: Project | None,
    actor: Actor,
) -> tuple[SourceBlob | None, bool]:
    """Return (blob, skipped): a skipped blob means the project already links this content."""
    digest = file_sha256(path)
    blob = session.exec(
        select(SourceBlob).where(
            SourceBlob.tenant_id == actor.tenant_id,
            SourceBlob.sha256 == digest,
        )
    ).first()
    if blob is None:
        blob = SourceBlob(
            tenant_id=actor.tenant_id,
            sha256=digest,
            size_bytes=stat.st_size,
            mime=mimetypes.guess_type(str(path))[0],
            first_seen_path=corpus_path(path),
        )
        session.add(blob)
        session.flush()
        return blob, False
    duplicate = session.exec(
        select(SourceDocument).where(
            SourceDocument.tenant_id == actor.tenant_id,
            SourceDocument.project_id == (project.id if project else None),
            SourceDocument.blob_id == blob.id,
        )
    ).first()
    return blob, duplicate is not None


def parse_ok(result: ParseResult) -> bool:
    return result.status == "parsed" and bool(result.fragments)


def store_document(
    session: Session,
    project: Project | None,
    blob: SourceBlob,
    path: Path,
    stat: Any,
    result: ParseResult,
    actor: Actor,
) -> SourceDocument:
    document = SourceDocument(
        tenant_id=actor.tenant_id,
        project_id=project.id if project else None,
        blob_id=blob.id,
        path=corpus_path(path),
        sha256=blob.sha256,
        mime=mimetypes.guess_type(str(path))[0],
        size_bytes=stat.st_size,
        doc_type=result.doc_type,
        captured_at=datetime.fromtimestamp(stat.st_mtime, tz=UTC),
        parse_status=result.status,
        parse_error=result.error,
        meta={**result.meta, "filename": path.name},
    )
    session.add(document)
    session.flush()
    return document


def store_fragments(session: Session, document: SourceDocument, result: ParseResult) -> int:
    for fragment in result.fragments:
        session.add(
            SourceFragment(
                document_id=document.id,
                locator_type=fragment.locator_type,
                locator=fragment.locator,
                node_path=fragment.node_path,
                raw_text=fragment.text,
                context_text=fragment.context,
                confidence=fragment.confidence,
                hash=fragment.hash,
            )
        )
    return len(result.fragments)


def store_candidates(
    session: Session, project: Project | None, result: ParseResult, actor: Actor
) -> int:
    stored = 0
    for fragment in result.fragments:
        text = fragment.text.strip()
        if len(text) < 4 or text.isdigit():
            continue
        session.add(
            CandidateRequirement(
                tenant_id=actor.tenant_id,
                project_id=project.id if project else None,
                raw_text=text,
                statement=text,
                confidence=fragment.confidence,
                review_status="pending",
            )
        )
        stored += 1
    return stored


def ingest_file(
    session: Session,
    path: Path,
    project: Project | None,
    summary: dict[str, Any],
    *,
    dry_run: bool,
    candidates: bool,
    actor: Actor,
) -> None:
    doc_type = detect_doc_type(path)
    if doc_type not in PARSEABLE_TYPES:
        summary["unsupported"] += 1
        return
    summary["files_seen"] += 1
    if not dry_run and document_exists(session, path, actor):
        summary["skipped_existing"] += 1
        return
    stat = path.stat()
    blob = None
    if not dry_run:
        blob, skipped = ensure_blob(session, path, stat, project, actor)
        if skipped:
            summary["skipped_existing"] += 1
            return
    result = parse_file(path)
    if not parse_ok(result):
        summary["failed"] += 1
        if result.error and len(summary["errors"]) < 20:
            summary["errors"].append({"path": str(path), "error": result.error})
        return
    if dry_run:
        summary["files_parsed"] += 1
        summary["fragments"] += len(result.fragments)
        return
    blob = cast(SourceBlob, blob)
    document = store_document(session, project, blob, path, stat, result, actor)
    summary["fragments"] += store_fragments(session, document, result)
    if candidates:
        summary["candidates"] += store_candidates(session, project, result, actor)
    session.commit()
    summary["files_parsed"] += 1
