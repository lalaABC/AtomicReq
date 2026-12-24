"""项目基础属性清洗、更新校验与审计快照辅助函数。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from app.core.errors import bad_request
from app.models import AppUser, Customer, ProjectRequirement


def clean_string_list(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        text = str(raw).strip()
        if text and text not in seen:
            seen.add(text)
            cleaned.append(text)
    return cleaned


def apply_project_scope_metadata(
    project: Any,
    payload: Any,
    *,
    session: Session | None = None,
    tenant_id: str | None = None,
) -> None:
    if payload.name is not None:
        cleaned_name = payload.name.strip()
        if not cleaned_name:
            raise bad_request("PROJECT_NAME_REQUIRED", "项目名称不能为空")
        project.name = cleaned_name
    if payload.endpoints is not None:
        project.endpoints = clean_string_list(payload.endpoints)
    if payload.tech_stack is not None:
        project.tech_stack = clean_string_list(payload.tech_stack)
    if "initial_brief" in getattr(payload, "model_fields_set", set()):
        raw_brief = getattr(payload, "initial_brief", None)
        project.initial_brief = (raw_brief or "").strip() or None
    if session is not None and tenant_id:
        sync_project_requirement_terminals(session, tenant_id, project, payload)


def sync_project_requirement_terminals(
    session: Session,
    tenant_id: str,
    project: Any,
    payload: Any,
) -> int:
    """当项目适用端点变更且调用方勾选同步时，将口径不符的已有项目需求终端更新为当前端点。"""
    if payload.endpoints is None or not getattr(payload, "sync_requirement_terminals", False):
        return 0
    endpoints = clean_string_list(list(project.endpoints or []))
    if not endpoints:
        return 0
    target_terminal = " / ".join(endpoints)
    allowed = set(endpoints)
    rows = session.exec(
        select(ProjectRequirement).where(
            ProjectRequirement.tenant_id == tenant_id,
            ProjectRequirement.project_id == project.id,
            ProjectRequirement.status == "included",
        )
    ).all()
    updated = 0
    for row in rows:
        parts = [p.strip() for p in (row.terminal or "").replace("、", "/").split("/") if p.strip()]
        if not parts or any(part not in allowed for part in parts):
            row.terminal = target_terminal
            session.add(row)
            updated += 1
    return updated


# 影响项目档案记忆（profile:project）的字段：任一出现在更新载荷里就需要同步。
PROFILE_MEMORY_FIELDS = frozenset({"name", "industry", "endpoints", "tech_stack", "initial_brief"})


def profile_memory_sync_needed(payload: Any) -> bool:
    """本次项目更新是否 touched 档案字段（是否同步记忆的判断口径）。"""
    fields = getattr(payload, "model_fields_set", set())
    return bool(fields & PROFILE_MEMORY_FIELDS)


def project_audit_snapshot(project: Any, *, include_created_by: bool = False) -> dict[str, Any]:
    snap: dict[str, Any] = {
        "name": project.name,
        "industry": project.industry,
        "endpoints": list(project.endpoints or []),
        "tech_stack": list(project.tech_stack or []),
        "initial_brief": project.initial_brief,
        "stage": project.stage,
        "department": project.department,
        "owner_id": project.owner_id,
        "status": project.status,
    }
    if include_created_by:
        snap["created_by"] = project.created_by
    return snap


def serialize_updated_project(project: Any) -> dict[str, Any]:
    return {
        "id": project.id,
        "code": project.code,
        "name": project.name,
        "industry": project.industry,
        "endpoints": list(project.endpoints or []),
        "tech_stack": list(project.tech_stack or []),
        "initial_brief": project.initial_brief,
        "stage": project.stage,
        "status": project.status,
        "department": project.department,
        "created_by": project.created_by,
        "updated_at": project.updated_at,
    }


def validate_project_links(
    session: Session,
    *,
    tenant_id: str,
    customer_id: str | None,
    owner_id: str | None,
) -> None:
    """项目客户与负责人链接的租户内有效性校验（从 lifecycle 拆出共用）。"""
    if customer_id:
        customer = session.get(Customer, customer_id)
        if customer is None or customer.tenant_id != tenant_id:
            raise bad_request("INVALID_CUSTOMER", "客户不存在或不属于当前租户")
    if owner_id:
        owner = session.get(AppUser, owner_id)
        if owner is None or owner.tenant_id != tenant_id or not owner.is_active:
            raise bad_request("INVALID_OWNER", "负责人不存在、已停用或不属于当前租户")
