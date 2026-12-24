"""项目生命周期：CRUD、列表摘要与从行业方案实例化。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import exists, or_
from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict
from app.models import (
    AppUser,
    Customer,
    Project,
)
from app.models.base import utcnow
from app.models.rbac import DATA_SCOPE_ALL, DATA_SCOPE_DEPARTMENT
from app.models.source import ARCHIVED_PROJECT_STAGES
from app.services import audit_service, project_memory_pipeline

from .access import (
    _visible_conditions,
    ensure_editable,
    require_project_access,
)
from .attributes import (
    apply_project_scope_metadata,
    profile_memory_sync_needed,
    project_audit_snapshot,
    validate_project_links,
)
from .creation import ensure_project_memory, finalize_new_project
from .lifecycle_validation import _normalize_department, _validate_project_stage
from .summary import _summary_counts, _summary_item, _summary_page, _summary_sources


def create_project(session: Session, actor: Actor, payload) -> Project:
    existing = session.exec(
        select(Project).where(Project.tenant_id == actor.tenant_id, Project.code == payload.code)
    ).first()
    if existing:
        if (
            payload.initial_brief
            and existing.created_by == actor.id
            and existing.initial_brief == payload.initial_brief
            and existing.name == payload.name
        ):
            return ensure_project_memory(session, actor, existing)
        raise conflict("PROJECT_CODE_EXISTS", f"Project code already exists: {payload.code}")

    owner_id = payload.owner_id or actor.id
    # Default owner may be a CLI/system actor id that is not an app_user row.
    validate_project_links(
        session,
        tenant_id=actor.tenant_id,
        customer_id=payload.customer_id,
        owner_id=payload.owner_id,
    )
    if actor.effective_data_scope == DATA_SCOPE_DEPARTMENT and not actor.department:
        raise bad_request(
            "DEPARTMENT_REQUIRED",
            "当前角色需要先配置部门/组，才能创建和查看本部门项目",
        )
    stage = _validate_project_stage(payload.stage)
    department = _normalize_department(payload.department)
    if actor.effective_data_scope != DATA_SCOPE_ALL:
        if payload.owner_id and payload.owner_id != actor.id:
            raise bad_request("OWNER_FORBIDDEN", "非管理员不能为其他人创建项目")
        if department and department != actor.department:
            raise bad_request("DEPARTMENT_FORBIDDEN", "非管理员只能创建本部门项目")
    if department is None:
        owner = session.get(AppUser, owner_id)
        department = owner.department if owner else actor.department

    project = Project(
        tenant_id=actor.tenant_id,
        code=payload.code,
        name=payload.name,
        initial_brief=payload.initial_brief,
        customer_id=payload.customer_id,
        industry=payload.industry,
        endpoints=[str(x).strip() for x in (payload.endpoints or []) if str(x).strip()],
        tech_stack=[str(x).strip() for x in (payload.tech_stack or []) if str(x).strip()],
        region=payload.region,
        stage=stage,
        department=department,
        created_by=actor.id,
        owner_id=owner_id,
        business_date=payload.business_date,
        source_dir=payload.source_dir,
    )
    session.add(project)
    finalize_new_project(session, actor, project, "created")
    session.refresh(project)
    return project


def list_projects(
    session: Session,
    *,
    tenant_id: str,
    limit: int = 50,
    offset: int = 0,
    include_archived: bool = False,
) -> tuple[int, list[Project]]:
    """Tenant-only listing kept for internal use; the project API uses list_project_summaries."""
    statement = select(Project).where(Project.tenant_id == tenant_id)
    if not include_archived:
        statement = statement.where(col(Project.stage).notin_(ARCHIVED_PROJECT_STAGES))
    rows = session.exec(statement.order_by(col(Project.created_at).desc())).all()
    return len(rows), list(rows[offset : offset + limit])


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _search_conditions(q: str, tenant_id: str) -> list[Any]:
    pattern = f"%{_escape_like(q)}%"
    return [
        or_(
            col(Project.code).ilike(pattern, escape="\\"),
            col(Project.name).ilike(pattern, escape="\\"),
            col(Project.industry).ilike(pattern, escape="\\"),
            col(Project.region).ilike(pattern, escape="\\"),
            exists().where(
                col(Customer.id) == col(Project.customer_id),
                col(Customer.tenant_id) == tenant_id,
                col(Customer.name).ilike(pattern, escape="\\"),
            ),
            exists().where(
                col(AppUser.id) == col(Project.owner_id),
                col(AppUser.tenant_id) == tenant_id,
                col(AppUser.display_name).ilike(pattern, escape="\\"),
            ),
        )
    ]


def list_project_summaries(
    session: Session,
    *,
    actor: Actor,
    q: str | None = None,
    stage: str | None = None,
    department: str | None = None,
    unassigned: bool = False,
    limit: int = 50,
    offset: int = 0,
    include_archived: bool = False,
) -> tuple[int, list[dict[str, Any]], dict[str, int]]:
    """Scope-filtered list read model with server search, stage counts and pagination."""
    base_conditions: list[Any] = [Project.tenant_id == actor.tenant_id]
    base_conditions.extend(_visible_conditions(actor))
    if q:
        base_conditions.extend(_search_conditions(q, actor.tenant_id))
    if unassigned:
        base_conditions.append(col(Project.department).is_(None))
    elif department:
        base_conditions.append(Project.department == department)

    page_conditions = list(base_conditions)
    if stage:
        page_conditions.append(
            col(Project.stage).in_(ARCHIVED_PROJECT_STAGES)
            if stage in ARCHIVED_PROJECT_STAGES
            else Project.stage == stage
        )
    elif not include_archived:
        page_conditions.append(col(Project.stage).notin_(ARCHIVED_PROJECT_STAGES))
    total, counts = _summary_counts(session, base_conditions, page_conditions)
    page = _summary_page(session, page_conditions, limit, offset)
    (
        rows,
        approved,
        requirements,
        customers,
        users,
        latest_reviews,
        proto_pages,
        doc_counts,
    ) = _summary_sources(session, actor, page)
    items = [
        _summary_item(
            project,
            approved,
            requirements,
            customers,
            users,
            latest_reviews,
            proto_pages,
            doc_counts,
        )
        for project in rows
    ]
    return total, items, counts


def _is_archive_toggle_only(project: Project, payload) -> bool:
    non_archive_fields = (
        "name",
        "customer_id",
        "industry",
        "region",
        "department",
        "owner_id",
        "business_date",
        "source_dir",
    )
    if any(getattr(payload, field, None) is not None for field in non_archive_fields):
        return False
    next_stage = getattr(payload, "stage", None)
    next_status = getattr(payload, "status", None)
    archiving = next_stage in ARCHIVED_PROJECT_STAGES or next_status == "archived"
    restoring = project.stage in ARCHIVED_PROJECT_STAGES or project.status == "archived"
    return bool(archiving or restoring)


def _apply_project_links_update(session, actor, project, payload) -> None:
    if payload.customer_id is not None:
        validate_project_links(
            session,
            tenant_id=actor.tenant_id,
            customer_id=payload.customer_id,
            owner_id=None,
        )
        project.customer_id = payload.customer_id
    if payload.owner_id is not None:
        if actor.effective_data_scope != DATA_SCOPE_ALL and payload.owner_id != project.owner_id:
            raise bad_request("OWNER_FORBIDDEN", "仅管理员可以变更项目负责人")
        validate_project_links(
            session,
            tenant_id=actor.tenant_id,
            customer_id=None,
            owner_id=payload.owner_id,
        )
        project.owner_id = payload.owner_id
    if payload.department is not None:
        department = _normalize_department(payload.department)
        if actor.effective_data_scope != DATA_SCOPE_ALL and department != project.department:
            raise bad_request("DEPARTMENT_FORBIDDEN", "仅管理员可以变更项目部门")
        project.department = department


def _apply_project_updates(session, actor, project, payload, before) -> None:
    _apply_project_links_update(session, actor, project, payload)
    apply_project_scope_metadata(project, payload, session=session, tenant_id=actor.tenant_id)
    for field in ("industry", "region", "stage", "business_date", "source_dir", "status"):
        value = getattr(payload, field)
        if value is not None:
            setattr(project, field, _validate_project_stage(value) if field == "stage" else value)
    if payload.stage is not None and payload.status is None:
        if project.stage in ARCHIVED_PROJECT_STAGES:
            project.status = "archived"
        elif before["stage"] in ARCHIVED_PROJECT_STAGES:
            project.status = "active"


def update_project(session: Session, actor: Actor, project_id: str, payload) -> Project:
    project = require_project_access(session, project_id, actor)
    if not _is_archive_toggle_only(project, payload):
        ensure_editable(session, project_id, actor.tenant_id)
    before = project_audit_snapshot(project, include_created_by=True)
    _apply_project_updates(session, actor, project, payload, before)
    project.updated_at = utcnow()
    session.add(project)
    if profile_memory_sync_needed(payload):
        # 档案字段变更自动同步项目记忆：同槽位取代旧档案，账本始终是最新的。
        project_memory_pipeline.sync_project_profile_memory(session, actor, project)
    audit_service.record(
        session,
        actor,
        object_type="project",
        object_id=project.id,
        action="updated",
        before=before,
        after=project_audit_snapshot(project),
    )
    session.commit()
    session.refresh(project)
    return project
