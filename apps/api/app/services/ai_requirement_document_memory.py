"""按阅读对象筛选当前项目已生效的记录。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import ProjectMemory
from app.services.customer_scope import public_text

type Row = dict[str, Any]


def confirmed_project_memories(session: Session, actor: Actor, project_id: str) -> list[Row]:
    rows = session.exec(
        select(ProjectMemory)
        .where(
            col(ProjectMemory.tenant_id) == actor.tenant_id,
            col(ProjectMemory.project_id) == project_id,
            col(ProjectMemory.status) == "active",
            col(ProjectMemory.source).not_in(["system", "question"]),
        )
        .order_by(col(ProjectMemory.id))
    ).all()
    return [
        {
            "category": row.category,
            "content": row.content,
            "visibility": (row.source_ref or {}).get("visibility", "internal"),
            "excluded_name": (
                (row.source_ref or {}).get("candidate_name")
                if row.source == "candidate_reject" and row.category == "exclusion"
                else None
            ),
        }
        for row in rows
    ]


def memory_terms(ctx: Row, internal: bool, private: tuple[str, ...]) -> list[Row]:
    terms = []
    for memory in ctx.get("memories") or []:
        if memory.get("status", "active") != "active" or memory.get("source") == "system":
            continue
        category, content = memory["category"], memory["content"]
        if not internal:
            if category == "exclusion" and memory.get("excluded_name"):
                content = memory["excluded_name"]
            elif memory.get("visibility") not in ("customer", "external", "public"):
                continue
            if category == "waiver":
                continue
            content = public_text(content, private)
        if content:
            terms.append({"category": category, "content": content})
    return sorted(terms, key=lambda term: (term["category"], term["content"]))
