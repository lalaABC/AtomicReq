"""库外共创（greenfield）需求项的创建与工时门禁。"""

from __future__ import annotations

from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, forbidden
from app.models import ProjectRequirement
from app.services import audit_service
from app.services.common import normalize_acceptance

from .estimate import _validate_greenfield_estimate

ESTIMATE_EDIT_PERMISSION = "estimate.edit"


def require_estimate_edit(actor: Actor) -> None:
    """手工维护工时只对组长/评审负责人与系统管理员开放。

    AI 生成的工时（采纳候选、异步回填）与组长核定工时走各自的受控路径，不经过本门禁。
    """
    if actor.has_permission(ESTIMATE_EDIT_PERMISSION):
        return
    raise forbidden(
        "ESTIMATE_EDIT_FORBIDDEN",
        "仅商务组长/评审负责人或系统管理员可手工维护工时",
    )


def _next_greenfield_code(session: Session, project_id: str) -> str:
    existing = set(
        session.exec(
            select(ProjectRequirement.code).where(ProjectRequirement.project_id == project_id)
        ).all()
    )
    index = 1
    while f"GF-{index:03d}" in existing:
        index += 1
    return f"GF-{index:03d}"


def create_greenfield_requirement(
    session: Session,
    actor: Actor,
    project_id: str,
    payload,
    custom_module_path: str | None,
    description: str | None,
) -> ProjectRequirement:
    name = (payload.name or "").strip()
    if not name:
        raise bad_request("GREENFIELD_NAME_REQUIRED", "库外共创项必须填写功能名称")
    code = (payload.code or "").strip() or _next_greenfield_code(session, project_id)
    if session.exec(
        select(ProjectRequirement).where(
            ProjectRequirement.project_id == project_id,
            ProjectRequirement.code == code,
        )
    ).first():
        raise conflict("REQUIREMENT_CODE_EXISTS", f"Requirement code exists: {code}")
    raw_estimate = getattr(payload, "estimate", None)
    if raw_estimate and getattr(payload, "source", "manual") != "agent":
        require_estimate_edit(actor)
    estimate = _validate_greenfield_estimate(raw_estimate)
    requirement = ProjectRequirement(
        tenant_id=actor.tenant_id,
        project_id=project_id,
        code=code,
        name=name,
        atom_version_id=None,
        origin="greenfield",
        custom_module_path=custom_module_path,
        description=description,
        derived_variant_id=None,
        variant_config={},
        priority=payload.priority,
        role=payload.role,
        terminal=payload.terminal,
        layer=getattr(payload, "layer", None),
        page_name=getattr(payload, "page_name", None),
        backend_dependencies=list(getattr(payload, "backend_dependencies", None) or []),
        project_rules=payload.project_rules,
        exclusions=payload.exclusions,
        acceptance_overrides=normalize_acceptance(payload.acceptance_overrides),
        capability_template_id=payload.capability_template_id,
        capability_template_version_id=payload.capability_template_version_id,
        module_id=payload.module_id,
        assembly_run_id=payload.assembly_run_id,
        assembly_candidate_id=payload.assembly_candidate_id,
        process_refs=payload.process_refs,
        source=payload.source,
        estimate=estimate,
    )
    session.add(requirement)
    audit_service.record(
        session,
        actor,
        object_type="project_requirement",
        object_id=requirement.id,
        action="created",
        after={
            "project_id": project_id,
            "code": code,
            "origin": "greenfield",
            "atom_version_id": None,
            "custom_module_path": custom_module_path,
            "estimate": estimate,
        },
    )
    session.flush()
    return requirement
