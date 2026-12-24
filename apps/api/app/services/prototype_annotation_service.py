"""原型页面批注（PrototypeAnnotation）的业务层 CRUD。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import not_found
from app.models import Prototype, PrototypeAnnotation
from app.models.base import utcnow
from app.services import audit_service


def list_annotations(
    session: Session, prototype: Prototype, *, page_id: str | None = None
) -> list[dict[str, Any]]:
    stmt = select(PrototypeAnnotation).where(PrototypeAnnotation.prototype_id == prototype.id)
    if page_id:
        stmt = stmt.where(PrototypeAnnotation.page_id == page_id)
    rows = session.exec(stmt.order_by(col(PrototypeAnnotation.created_at))).all()
    return [
        {
            "id": row.id,
            "pageId": row.page_id,
            "selector": row.selector,
            "rect": row.rect,
            "note": row.note,
            "status": row.status,
            "authorId": row.author_id,
            "createdAt": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


def add_annotation(
    session: Session, actor: Actor, prototype: Prototype, payload: Any
) -> PrototypeAnnotation:
    annotation = PrototypeAnnotation(
        tenant_id=prototype.tenant_id,
        prototype_id=prototype.id,
        page_id=payload.page_id,
        selector=payload.selector,
        rect=payload.rect or {},
        note=payload.note or "",
        author_id=actor.id,
    )
    session.add(annotation)
    audit_service.record(
        session,
        actor,
        object_type="prototype_annotation",
        object_id=annotation.id,
        action="created",
        after={"prototypeId": prototype.id, "pageId": payload.page_id},
    )
    session.commit()
    session.refresh(annotation)
    return annotation


def update_annotation(
    session: Session,
    actor: Actor,
    prototype: Prototype,
    annotation_id: str,
    payload: Any,
) -> PrototypeAnnotation:
    annotation = session.get(PrototypeAnnotation, annotation_id)
    if annotation is None or annotation.prototype_id != prototype.id:
        raise not_found("prototype_annotation", annotation_id)
    if payload.note is not None:
        annotation.note = payload.note
    if payload.status is not None:
        annotation.status = payload.status
    annotation.updated_at = utcnow()
    audit_service.record(
        session,
        actor,
        object_type="prototype_annotation",
        object_id=annotation.id,
        action="updated",
        after={"status": annotation.status},
    )
    session.add(annotation)
    session.commit()
    session.refresh(annotation)
    return annotation


def delete_annotation(
    session: Session, actor: Actor, prototype: Prototype, annotation_id: str
) -> None:
    annotation = session.get(PrototypeAnnotation, annotation_id)
    if annotation is None or annotation.prototype_id != prototype.id:
        raise not_found("prototype_annotation", annotation_id)
    session.delete(annotation)
    audit_service.record(
        session,
        actor,
        object_type="prototype_annotation",
        object_id=annotation_id,
        action="deleted",
    )
    session.commit()


def mark_resolved(session: Session, prototype: Prototype, annotation_ids: list[str]) -> list[str]:
    """在局部修改完成后，把关联的批注批量标记为 resolved（不单独提交）。"""
    resolved_ids: list[str] = []
    for aid in annotation_ids:
        row = session.get(PrototypeAnnotation, str(aid))
        if row is not None and row.prototype_id == prototype.id and row.status != "resolved":
            row.status = "resolved"
            row.updated_at = utcnow()
            session.add(row)
            resolved_ids.append(row.id)
    return resolved_ids
