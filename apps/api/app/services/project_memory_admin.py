"""项目记忆的人工写操作：新增、编辑、确认、驳回、撤回。

从 project_memory_service 拆出以满足单文件行数红线；取代链内核（_supersede_scope
/ upsert_scoped_memory）仍在 service，写操作只负责参数校验、状态流转与审计。
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session

from app.core.actor import Actor
from app.core.errors import bad_request, conflict
from app.models.base import utcnow
from app.services.project_memory_service import (
    HUMAN_CATEGORIES,
    _audit,
    _clean_scope_key,
    _clean_text,
    _clean_title,
    _load_memory,
    _memory_item,
    _supersede_scope,
    _validate_category,
    upsert_scoped_memory,
)


def create_memory(session: Session, actor: Actor, project_id: str, payload: Any) -> dict[str, Any]:
    """人工直写记忆：默认立即生效，同槽位自动取代旧条。"""
    from app.services.project.access import ensure_editable

    ensure_editable(session, project_id, actor.tenant_id)
    content = _clean_text(payload.content)
    if not content:
        raise bad_request("MEMORY_CONTENT_REQUIRED", "记忆内容不能为空")
    category = _validate_category(payload.category, allowed=HUMAN_CATEGORIES)
    source = _clean_text(getattr(payload, "source", "") or "") or "human"
    if source not in {"human", "closure_review"}:
        raise bad_request("MEMORY_SOURCE_INVALID", "人工写入的来源只能是人工或闭环质检")
    row = upsert_scoped_memory(
        session,
        actor,
        project_id=project_id,
        category=category,
        content=content,
        title=_clean_title(getattr(payload, "title", None), fallback=content.splitlines()[0]),
        scope_key=_clean_scope_key(getattr(payload, "scope_key", None)),
        source=source,
        source_ref=getattr(payload, "source_ref", None) or {},
        status="active",
        confirmed_by=actor.id,
        confirmed_at=utcnow(),
    )
    session.commit()
    return _memory_item(row)


def update_memory(
    session: Session, actor: Actor, project_id: str, memory_id: str, payload: Any
) -> dict[str, Any]:
    """编辑记忆：生效条新建版本并取代旧条；待确认提议原地修正、仍保持待确认。

    - 生效条（active）：旧条置 superseded，新条明确写 supersedes_id = 旧条 id；
    - 待确认提议（pending）：只修正内容/类别/标题，状态保持 pending，绝不绕过人工确认；
    - 其余状态（已驳回/已取代/已撤回）不可编辑。
    """
    from app.services.project.access import ensure_editable

    ensure_editable(session, project_id, actor.tenant_id)
    row = _load_memory(session, actor, project_id, memory_id)
    original_status = row.status
    if original_status not in {"active", "pending"}:
        raise conflict("MEMORY_NOT_EDITABLE", "只有生效或待确认的记忆可以编辑")
    fields = getattr(payload, "model_fields_set", set())
    content = _clean_text(payload.content) if "content" in fields else row.content
    if not content:
        raise bad_request("MEMORY_CONTENT_REQUIRED", "记忆内容不能为空")
    category = (
        _validate_category(payload.category, allowed=HUMAN_CATEGORIES)
        if "category" in fields
        else row.category
    )
    title = (
        _clean_title(payload.title, fallback=content.splitlines()[0])
        if "title" in fields
        else row.title
    )
    scope_key = row.scope_key
    if "scope_key" in fields:
        scope_key = _clean_scope_key(payload.scope_key)

    if original_status == "pending":
        # 待确认提议只做修正：状态与来源不变，等人工确认后才生效（ADR-0003）。
        row.content = content
        row.category = category
        row.title = title
        row.scope_key = scope_key
        row.updated_at = utcnow()
        session.add(row)
        _audit(
            session,
            actor,
            row,
            "edited",
            before={"status": "pending"},
            after={"status": "pending", "title": title},
        )
        session.commit()
        return _memory_item(row)

    row.status = "superseded"
    row.updated_at = utcnow()
    session.add(row)
    _audit(
        session,
        actor,
        row,
        "superseded",
        before={"status": "active"},
        after={"status": "superseded", "edited_into": True},
    )
    replacement = upsert_scoped_memory(
        session,
        actor,
        project_id=project_id,
        category=category,
        content=content,
        title=title,
        scope_key=scope_key,
        source=row.source if row.source != "ai" else "human",
        source_ref=row.source_ref or {},
        status="active",
        confirmed_by=actor.id,
        confirmed_at=utcnow(),
    )
    # 编辑产生的取代链必须精确指向被编辑的旧条（不能是 None）。
    replacement.supersedes_id = row.id
    session.add(replacement)
    _audit(
        session,
        actor,
        replacement,
        "edited",
        after={"supersedes_id": row.id, "title": title},
    )
    session.commit()
    return _memory_item(replacement)


def confirm_memory(
    session: Session, actor: Actor, project_id: str, memory_id: str, payload: Any
) -> dict[str, Any]:
    """确认 pending 的 AI 提议为生效；可选带上修改后的字段。"""
    from app.services.project.access import ensure_editable

    ensure_editable(session, project_id, actor.tenant_id)
    row = _load_memory(session, actor, project_id, memory_id)
    if row.status != "pending":
        raise conflict("MEMORY_NOT_PENDING", "只有待确认的提议可以确认生效")
    fields = getattr(payload, "model_fields_set", set())
    content = _clean_text(payload.content) if "content" in fields else row.content
    if not content:
        raise bad_request("MEMORY_CONTENT_REQUIRED", "记忆内容不能为空")
    category = (
        _validate_category(payload.category, allowed=HUMAN_CATEGORIES)
        if "category" in fields
        else row.category
    )
    row.title = (
        _clean_title(payload.title, fallback=content.splitlines()[0])
        if "title" in fields or not row.title
        else row.title
    )
    row.content = content
    row.category = category
    previous = (
        _supersede_scope(session, actor, actor.tenant_id, project_id, row.scope_key, skip_id=row.id)
        if row.scope_key
        else None
    )
    row.supersedes_id = previous.id if previous is not None else None
    row.status = "active"
    row.confirmed_by = actor.id
    row.confirmed_at = utcnow()
    row.updated_at = utcnow()
    session.add(row)
    _audit(
        session,
        actor,
        row,
        "confirmed",
        after={"status": "active", "supersedes_id": row.supersedes_id},
    )
    session.commit()
    return _memory_item(row)


def reject_memory(
    session: Session, actor: Actor, project_id: str, memory_id: str
) -> dict[str, Any]:
    """驳回 pending 提议：不进入生效目录，仅留痕。"""
    from app.services.project.access import ensure_editable

    ensure_editable(session, project_id, actor.tenant_id)
    row = _load_memory(session, actor, project_id, memory_id)
    if row.status != "pending":
        raise conflict("MEMORY_NOT_PENDING", "只有待确认的提议可以驳回")
    row.status = "rejected"
    row.updated_at = utcnow()
    session.add(row)
    _audit(
        session,
        actor,
        row,
        "rejected",
        before={"status": "pending"},
        after={"status": "rejected"},
    )
    session.commit()
    return _memory_item(row)


def withdraw_memory(
    session: Session, actor: Actor, project_id: str, memory_id: str
) -> dict[str, Any]:
    """撤回已生效记忆：红线变化同样留痕，绝不物理删除。"""
    from app.services.project.access import ensure_editable

    ensure_editable(session, project_id, actor.tenant_id)
    row = _load_memory(session, actor, project_id, memory_id)
    if row.status != "active":
        raise conflict("MEMORY_NOT_ACTIVE", "只有生效中的记忆可以撤回")
    row.status = "withdrawn"
    row.updated_at = utcnow()
    session.add(row)
    _audit(
        session,
        actor,
        row,
        "withdrawn",
        before={"status": "active"},
        after={"status": "withdrawn"},
    )
    session.commit()
    return _memory_item(row)
