"""需求装配会话输入的项目上下文摘要（从 ai_requirement_service 拆出）。

模块计数摘要与已有流程摘要只给轻量结构，模型要明细时用只读工具拉取。
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import ProjectFlow


def _existing_flows(session: Session, actor: Actor, project_id: str) -> list[dict[str, Any]]:
    rows = session.exec(
        select(ProjectFlow)
        .where(
            ProjectFlow.tenant_id == actor.tenant_id,
            ProjectFlow.project_id == project_id,
        )
        .order_by(col(ProjectFlow.created_at), ProjectFlow.id)
    ).all()
    return [
        {
            "title": row.title,
            "status": row.status,
            "steps": [
                str(step.get("label") or "") for step in (row.steps or []) if isinstance(step, dict)
            ],
        }
        for row in rows
    ]


def _first_module(module_path: Any) -> str:
    return str(module_path or "未归类").split("/")[0].strip() or "未归类"


def _module_scope_summary(requirements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """项目模块级需求计数摘要（只给模块与条数，不给全量明细）。"""
    counts: dict[str, int] = {}
    for row in requirements:
        key = _first_module(row.get("module_path"))
        counts[key] = counts.get(key, 0) + 1
    return [{"module": name, "count": count} for name, count in counts.items()]
