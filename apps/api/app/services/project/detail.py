"""项目详情读模型：详情组装、原型页数与文档版本数统计、客户及负责人名称解析。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import AppUser, Customer, DocumentManifest, DocumentVersion, Prototype
from app.services.common import estimate_totals, round_hours

from .access import latest_review, require_project_access
from .requirements import list_requirements
from .requirements_serialize import _requirement_dict, requirement_scope_summary


def _customer_scope_source(row: dict[str, Any]) -> dict[str, Any]:
    """Let customer_scope see the read-only effective description fallback."""
    description = row.get("description")
    if isinstance(description, str) and description.strip():
        return row
    effective = row.get("effective_scope")
    fallback = effective.get("description") if isinstance(effective, dict) else None
    if isinstance(fallback, str) and fallback.strip():
        return {**row, "description": fallback}
    return row


def get_project(session: Session, project_id: str, actor: Actor) -> dict[str, Any]:
    project = require_project_access(session, project_id, actor)
    latest = latest_review(session, project)
    locked = latest is not None and (
        latest.status in {"submitted", "pending_approval"}
        or (latest.status == "approved" and latest.version != project.draft_base_version)
    )
    approved = latest if latest is not None and locked and latest.status == "approved" else None
    hours_diagnostic: dict[str, Any] | None = None
    if locked and latest is not None and latest.status == "approved":
        from app.services.project_review_snapshot import approved_workspace_rows

        rows, hours_diagnostic = approved_workspace_rows(session, actor, latest)
        for row in rows:
            row["effective_scope"] = requirement_scope_summary(row)
    else:
        rows = [
            _requirement_dict(row, session, actor.tenant_id)
            for row in list_requirements(session, project_id, actor.tenant_id)
        ]
    from app.services.customer_scope import customer_scope, private_values, public_text

    private = (project.id, project.code, project.customer_id or "")
    for row in rows:
        row["customer_scope"] = customer_scope(_customer_scope_source(row), private)
        row["customer_name"] = (
            public_text(row.get("name"), (*private, *private_values(row))) or "交付功能"
        )
    proto_page_count = int(
        session.exec(
            select(Prototype.page_count)
            .where(
                Prototype.tenant_id == actor.tenant_id,
                Prototype.project_id == project.id,
                Prototype.status != "archived",
            )
            .order_by(col(Prototype.updated_at).desc())
        ).first()
        or 0
    )
    doc_version_count = int(
        session.exec(
            select(DocumentVersion.id)
            .join(DocumentManifest, col(DocumentManifest.id) == col(DocumentVersion.manifest_id))
            .where(
                DocumentManifest.tenant_id == actor.tenant_id,
                DocumentManifest.project_id == project.id,
            )
        )
        .all()
        .__len__()
    )
    included = [row for row in rows if row.get("status") == "included"]
    totals = estimate_totals(row.get("estimate") for row in included)
    return {
        "id": project.id,
        "code": project.code,
        "name": project.name,
        "customer_id": project.customer_id,
        "customer_name": _customer_name(session, project.customer_id, actor.tenant_id),
        "industry": project.industry,
        "region": project.region,
        "stage": project.stage,
        "department": project.department,
        "created_by": project.created_by,
        "created_by_name": _owner_name(session, project.created_by, actor.tenant_id),
        "owner_id": project.owner_id,
        "owner_name": _owner_name(session, project.owner_id, actor.tenant_id),
        "business_date": project.business_date,
        "source_dir": project.source_dir,
        "status": project.status,
        "updated_at": project.updated_at,
        "requirements": rows,
        "revision_locked": locked,
        "initial_brief": project.initial_brief,
        "endpoints": list(project.endpoints or []),
        "tech_stack": list(project.tech_stack or []),
        "can_confirm_questions": actor.has_permission("review.submit"),
        "revision": latest.version if latest and locked else (latest.version if latest else 0) + 1,
        "approved_hash": approved.approved_hash if approved else None,
        "approved_review_id": approved.id if approved else None,
        "approved_hours_diagnostic": hours_diagnostic,
        "requirement_count": len(rows),
        "included_count": len(included),
        "prototype_page_count": proto_page_count,
        "document_version_count": doc_version_count,
        "totals": totals,
        "total_hours": round_hours(sum(totals.values())),
    }


def _customer_name(session: Session, customer_id: str | None, tenant_id: str) -> str | None:
    if not customer_id:
        return None
    customer = session.get(Customer, customer_id)
    if customer is None or customer.tenant_id != tenant_id:
        return None
    return customer.name


def _owner_name(session: Session, owner_id: str | None, tenant_id: str) -> str | None:
    if not owner_id:
        return None
    user = session.get(AppUser, owner_id)
    if user is None or user.tenant_id != tenant_id:
        return None
    return user.display_name
