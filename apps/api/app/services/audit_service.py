from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import AuditEvent

CLOSURE_REVIEW_OBJECT_TYPE = "project_closure_review"


def record(
    session: Session,
    actor: Actor,
    *,
    object_type: str,
    object_id: str,
    action: str,
    before: Any = None,
    after: Any = None,
    reason: str | None = None,
) -> AuditEvent:
    event = AuditEvent(
        tenant_id=actor.tenant_id,
        actor_id=actor.id,
        role=actor.role,
        at=datetime.now(UTC),
        object_type=object_type,
        object_id=object_id,
        action=action,
        before=before,
        after=after,
        reason=reason,
    )
    session.add(event)
    return event


def record_and_commit(
    session: Session,
    actor: Actor,
    object_type: str,
    object_id: str,
    action: str,
    before: Any = None,
    after: Any = None,
    reason: str | None = None,
) -> AuditEvent:
    """记录后立即提交：路由层不允许自己提交事务。"""
    event = record(
        session,
        actor,
        object_type=object_type,
        object_id=object_id,
        action=action,
        before=before,
        after=after,
        reason=reason,
    )
    session.commit()
    return event


def list_events(
    session: Session,
    *,
    tenant_id: str,
    object_type: str | None = None,
    object_id: str | None = None,
    limit: int,
) -> list[AuditEvent]:
    """留痕查询：闭环审核按项目精确过滤；宽查询默认排除闭环审核，避免横向披露。"""
    if object_type == CLOSURE_REVIEW_OBJECT_TYPE:
        statement = select(AuditEvent).where(
            AuditEvent.tenant_id == tenant_id,
            AuditEvent.object_type == CLOSURE_REVIEW_OBJECT_TYPE,
            AuditEvent.object_id == object_id,
        )
    else:
        statement = select(AuditEvent).where(
            AuditEvent.tenant_id == tenant_id,
            AuditEvent.object_type != CLOSURE_REVIEW_OBJECT_TYPE,
        )
        if object_type:
            statement = statement.where(AuditEvent.object_type == object_type)
        if object_id:
            statement = statement.where(AuditEvent.object_id == object_id)
    return list(session.exec(statement.order_by(col(AuditEvent.at).desc()).limit(limit)).all())
