from __future__ import annotations

from sqlalchemy import and_, func
from sqlmodel import col, select

from app.models import (
    AppUser,
    Baseline,
    Customer,
    DocumentManifest,
    DocumentVersion,
    Project,
    ProjectRequirement,
    ProjectReview,
    Prototype,
)
from app.models.source import ARCHIVED_PROJECT_STAGES
from app.services.common import estimate_totals, round_hours


def _summary_counts(session, base_conditions, page_conditions):
    total = int(
        session.exec(select(func.count()).select_from(Project).where(*page_conditions)).one() or 0
    )
    stage_rows = session.exec(
        select(Project.stage, func.count()).where(*base_conditions).group_by(Project.stage)
    ).all()
    stage_counts = {str(stage_key): int(count) for stage_key, count in stage_rows}
    counts = dict(stage_counts)
    counts["active"] = sum(
        count for key, count in stage_counts.items() if key not in ARCHIVED_PROJECT_STAGES
    )
    counts["total"] = sum(stage_counts.values())
    return total, counts


def _summary_page(session, page_conditions, limit, offset):
    latest_review_id = (
        select(ProjectReview.id)
        .where(
            col(ProjectReview.project_id) == col(Project.id),
            col(ProjectReview.tenant_id) == col(Project.tenant_id),
        )
        .order_by(col(ProjectReview.version).desc())
        .limit(1)
        .correlate(Project)
        .scalar_subquery()
    )
    return session.exec(
        select(Project, ProjectReview, Baseline)
        .select_from(Project)
        .outerjoin(
            ProjectReview,
            and_(
                col(ProjectReview.id) == latest_review_id,
                col(ProjectReview.status) == "approved",
                col(ProjectReview.version).is_distinct_from(Project.draft_base_version),
            ),
        )
        .outerjoin(
            Baseline,
            and_(
                col(Baseline.id) == col(ProjectReview.baseline_id),
                col(Baseline.project_id) == col(Project.id),
                col(Baseline.tenant_id) == col(Project.tenant_id),
            ),
        )
        .where(*page_conditions)
        .order_by(col(Project.updated_at).desc(), col(Project.id).desc())
        .offset(offset)
        .limit(limit)
    ).all()


def _summary_artifacts_and_reviews(session, tenant_id: str, project_ids: list[str]):
    if not project_ids:
        return {}, {}, {}
    latest_reviews: dict[str, ProjectReview] = {}
    for rev in session.exec(
        select(ProjectReview)
        .where(
            ProjectReview.tenant_id == tenant_id,
            col(ProjectReview.project_id).in_(project_ids),
        )
        .order_by(col(ProjectReview.version).desc())
    ).all():
        latest_reviews.setdefault(rev.project_id, rev)

    proto_pages: dict[str, int] = {}
    for proto in session.exec(
        select(Prototype)
        .where(
            Prototype.tenant_id == tenant_id,
            col(Prototype.project_id).in_(project_ids),
            Prototype.status != "archived",
        )
        .order_by(col(Prototype.updated_at).desc())
    ).all():
        proto_pages.setdefault(proto.project_id, int(proto.page_count or 0))

    doc_counts: dict[str, int] = {}
    for pid, cnt in session.exec(
        select(DocumentManifest.project_id, func.count(col(DocumentVersion.id)))
        .join(DocumentVersion, col(DocumentVersion.manifest_id) == col(DocumentManifest.id))
        .where(
            DocumentManifest.tenant_id == tenant_id,
            col(DocumentManifest.project_id).in_(project_ids),
        )
        .group_by(DocumentManifest.project_id)
    ).all():
        doc_counts[str(pid)] = int(cnt or 0)
    return latest_reviews, proto_pages, doc_counts


def _summary_sources(session, actor, page):
    from app.services.project_review_snapshot import approved_workspace_rows

    rows = [project for project, _review, _baseline in page]
    approved = {}
    for project, review, baseline in page:
        if review is not None:
            approved[project.id], _ = approved_workspace_rows(
                session, actor, review, baseline=baseline
            )
    draft_ids = [project.id for project in rows if project.id not in approved]
    requirements: dict[str, list[ProjectRequirement]] = {}
    if draft_ids:
        for requirement in session.exec(
            select(ProjectRequirement).where(
                col(ProjectRequirement.project_id).in_(draft_ids),
                ProjectRequirement.tenant_id == actor.tenant_id,
            )
        ).all():
            requirements.setdefault(requirement.project_id, []).append(requirement)
    customer_ids = {project.customer_id for project in rows if project.customer_id}
    customers = (
        {
            customer.id: customer
            for customer in session.exec(
                select(Customer).where(
                    col(Customer.id).in_(customer_ids), Customer.tenant_id == actor.tenant_id
                )
            ).all()
        }
        if customer_ids
        else {}
    )
    latest_reviews, proto_pages, doc_counts = _summary_artifacts_and_reviews(
        session, actor.tenant_id, [project.id for project in rows]
    )
    user_ids = {project.owner_id for project in rows if project.owner_id} | {
        rev.submitted_by
        for rev in latest_reviews.values()
        if rev.submitted_by and rev.submitted_by not in {"migration", "dev-admin"}
    }
    users = (
        {
            user.id: user
            for user in session.exec(
                select(AppUser).where(
                    col(AppUser.id).in_(user_ids), AppUser.tenant_id == actor.tenant_id
                )
            ).all()
        }
        if user_ids
        else {}
    )
    return rows, approved, requirements, customers, users, latest_reviews, proto_pages, doc_counts


def _summary_item(
    project,
    approved,
    requirements,
    customers,
    users,
    latest_reviews=None,
    proto_pages=None,
    doc_counts=None,
):
    approved_rows = approved.get(project.id)
    draft_rows = requirements.get(project.id, [])
    read_rows = approved_rows if approved_rows is not None else draft_rows
    included = [
        row
        for row in read_rows
        if (row.get("status") if isinstance(row, dict) else row.status) == "included"
    ]
    standard = [
        row
        for row in included
        if (row.get("origin") if isinstance(row, dict) else row.origin) != "greenfield"
        and not (row.get("variant_config") if isinstance(row, dict) else row.variant_config)
        and not (row.get("derived_variant_id") if isinstance(row, dict) else row.derived_variant_id)
    ]
    totals = estimate_totals(
        row.get("estimate") if isinstance(row, dict) else row.estimate for row in included
    )
    customer = customers.get(project.customer_id) if project.customer_id else None
    owner = users.get(project.owner_id) if project.owner_id else None
    latest_rev = (latest_reviews or {}).get(project.id)
    submitter_name = None
    if latest_rev and latest_rev.submitted_by:
        if latest_rev.submitted_by == "dev-admin":
            submitter_name = "系统管理员"
        else:
            submitter = users.get(latest_rev.submitted_by)
            submitter_name = submitter.display_name if submitter else None
    return {
        "id": project.id,
        "code": project.code,
        "name": project.name,
        "customer_id": project.customer_id,
        "customer_name": customer.name if customer else None,
        "industry": project.industry,
        "region": project.region,
        "stage": project.stage,
        "department": project.department,
        "created_by": project.created_by,
        "status": project.status,
        "owner_id": project.owner_id,
        "owner_name": owner.display_name if owner else None,
        "latest_review_id": latest_rev.id if latest_rev else None,
        "latest_review_status": latest_rev.status if latest_rev else None,
        "latest_review_version": latest_rev.version if latest_rev else None,
        "submitted_by": latest_rev.submitted_by if latest_rev else None,
        "submitted_by_name": submitter_name,
        "submitted_at": latest_rev.submitted_at if latest_rev else None,
        "submit_comment": (
            latest_rev.comment
            if latest_rev and latest_rev.status in {"submitted", "pending_approval"}
            else None
        ),
        "prototype_page_count": (proto_pages or {}).get(project.id, 0),
        "document_version_count": (doc_counts or {}).get(project.id, 0),
        "requirement_count": len(read_rows),
        "included_count": len(included),
        "standard_count": len(standard),
        "variant_count": len(included) - len(standard),
        "total_hours": round_hours(sum(totals.values())),
        "updated_at": project.updated_at,
    }
