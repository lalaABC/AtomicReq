"""评审模块的共享常量与读取辅助。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session

from app.core.actor import Actor
from app.core.errors import not_found
from app.models import ProjectReview
from app.services import project_service
from app.services.common import estimate_totals, round_hours

ESTIMATE_ROLES = ("product", "design", "frontend", "backend", "test")
ROLE_LABELS = {
    "product": "产品",
    "design": "设计",
    "frontend": "前端",
    "backend": "后端",
    "test": "测试",
}


def _can_submit_review(actor: Actor) -> bool:
    return actor.has_permission("review.submit")


def _can_decide_review(actor: Actor) -> bool:
    return actor.has_permission("review.approve")


def _require_review(
    session: Session, project_id: str, review_id: str, actor: Actor
) -> ProjectReview:
    project_service.require_project_access(session, project_id, actor)
    review = session.get(ProjectReview, review_id)
    if review is None or review.tenant_id != actor.tenant_id or review.project_id != project_id:
        raise not_found("project_review", review_id)
    return review


def _included_items(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        item
        for item in snapshot.get("requirements") or []
        if isinstance(item, dict) and item.get("status") == "included"
    ]


def _totals(items: list[dict[str, Any]]) -> tuple[dict[str, float], float]:
    totals = estimate_totals(item.get("estimate") for item in items)
    return totals, round_hours(sum(totals.values()))


def _sync_snapshot_totals(snapshot: dict[str, Any]) -> tuple[dict[str, float], float]:
    totals, total = _totals(_included_items(snapshot))
    snapshot["totals"] = totals
    snapshot["total_hours"] = total
    return totals, total
