"""项目记忆账本：版本化事实与范围红线的读写、取代链与人工决策。

设计见「记忆 = 一套可审计的分层账本」（ADR-0003：AI 提议、人工门禁生效）：
- 行永不物理删除，所有状态变更走 audit_service 留痕；
- 同 `scope_key` 写入新版本时，同项目同槽位的 active 条目在同一事务内置为
  superseded，新条 `supersedes_id` 指向紧邻前一版（取代链）；
- AI 产出只允许 pending，人工确认后才进入生效目录。
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, not_found
from app.models import ProjectMemory
from app.models.base import utcnow
from app.services import audit_service
from app.services.project_memory_catalog import CATEGORIES

# AI 提议不允许自封「已知悉豁免」：waiver 只能由人工在质检里拍板。
AI_PROPOSAL_CATEGORIES = frozenset({"fact", "decision", "exclusion", "preference"})
HUMAN_CATEGORIES = CATEGORIES
MAX_PROPOSALS = 8
TITLE_LIMIT = 120
SCOPE_KEY_LIMIT = 160


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _clean_title(value: Any, *, fallback: str = "") -> str:
    return (_clean_text(value) or fallback)[:TITLE_LIMIT]


def _clean_scope_key(value: Any) -> str | None:
    key = _clean_text(value)
    if not key:
        return None
    if len(key) > SCOPE_KEY_LIMIT:
        raise bad_request("MEMORY_SCOPE_KEY_INVALID", f"主题槽位键不能超过 {SCOPE_KEY_LIMIT} 字符")
    return key


def _validate_category(value: Any, *, allowed: frozenset[str]) -> str:
    category = _clean_text(value)
    if category not in allowed:
        names = "、".join(sorted(allowed))
        raise bad_request("MEMORY_CATEGORY_INVALID", f"记忆类别必须是：{names}")
    return category


def _load_memory(session: Session, actor: Actor, project_id: str, memory_id: str) -> ProjectMemory:
    row = session.get(ProjectMemory, memory_id)
    if row is None or row.tenant_id != actor.tenant_id or row.project_id != project_id:
        raise not_found("project_memory", memory_id)
    return row


def _audit(
    session: Session,
    actor: Actor,
    row: ProjectMemory,
    action: str,
    *,
    before: dict | None = None,
    after: dict | None = None,
    reason: str | None = None,
) -> None:
    audit_service.record(
        session,
        actor,
        object_type="project_memory",
        object_id=row.id,
        action=action,
        before=before,
        after=after,
        reason=reason,
    )


def _supersede_scope(
    session: Session,
    actor: Actor,
    tenant_id: str,
    project_id: str,
    scope_key: str,
    *,
    skip_id: str | None = None,
) -> ProjectMemory | None:
    """同事务把同项目同槽位的 active 条目置为 superseded；返回紧邻前一版。

    with_for_update 序列化同主题并发写入，保证任何时刻每个槽位只有一条 active。
    """
    statement = (
        select(ProjectMemory)
        .where(
            ProjectMemory.tenant_id == tenant_id,
            ProjectMemory.project_id == project_id,
            ProjectMemory.scope_key == scope_key,
            ProjectMemory.status == "active",
        )
        .order_by(col(ProjectMemory.created_at).desc(), col(ProjectMemory.id).desc())
        .with_for_update()
    )
    if skip_id:
        statement = statement.where(col(ProjectMemory.id) != skip_id)
    rows = list(session.exec(statement).all())
    previous = rows[0] if rows else None
    for row in rows:
        row.status = "superseded"
        row.updated_at = utcnow()
        session.add(row)
        _audit(
            session,
            actor,
            row,
            "superseded",
            before={"status": "active"},
            after={"status": "superseded"},
        )
    return previous


def upsert_scoped_memory(
    session: Session,
    actor: Actor,
    *,
    project_id: str,
    category: str,
    content: str,
    title: str = "",
    scope_key: str | None = None,
    source: str = "human",
    source_ref: dict | None = None,
    status: str = "active",
    proposed_by: str | None = None,
    confirmed_by: str | None = None,
    confirmed_at: Any = None,
    supersede: bool = True,
) -> ProjectMemory:
    """统一写入入口：status='active' 且带 scope_key 时先执行取代链。"""
    active_write = bool(scope_key) and supersede and status == "active"
    resolved_scope = scope_key or ""
    previous = (
        _supersede_scope(session, actor, actor.tenant_id, project_id, resolved_scope)
        if active_write
        else None
    )
    now = utcnow() if status == "active" else None
    row = ProjectMemory(
        tenant_id=actor.tenant_id,
        project_id=project_id,
        category=category,
        content=content,
        title=title,
        scope_key=scope_key,
        status=status,
        source=source,
        source_ref=source_ref if isinstance(source_ref, dict) else {},
        supersedes_id=previous.id if previous is not None else None,
        proposed_by=proposed_by,
        confirmed_by=confirmed_by,
        confirmed_at=now,
    )
    session.add(row)
    session.flush()
    _audit(
        session,
        actor,
        row,
        "created",
        after={
            "project_id": project_id,
            "category": category,
            "status": status,
            "scope_key": scope_key,
            "supersedes_id": row.supersedes_id,
        },
    )
    return row


def _memory_item(row: ProjectMemory) -> dict[str, Any]:
    return {
        "id": row.id,
        "category": row.category,
        "title": row.title,
        "content": row.content,
        "scope_key": row.scope_key,
        "status": row.status,
        "source": row.source,
        "source_ref": row.source_ref if isinstance(row.source_ref, dict) else {},
        "supersedes_id": row.supersedes_id,
        "proposed_by": row.proposed_by,
        "confirmed_at": row.confirmed_at,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }
