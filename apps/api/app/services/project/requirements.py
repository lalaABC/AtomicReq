"""项目需求项 CRUD、依赖推导与附加。"""

from __future__ import annotations

import re  # noqa: F401  拆分前可导入名，保留对外命名空间
from collections import deque  # noqa: F401  拆分前可导入名，保留对外命名空间
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import (  # noqa: F401  AtomDependency 为拆分前可导入名
    Atom,
    AtomDependency,
    AtomVersion,
    ProjectRequirement,
    RequirementVariant,
)
from app.models.base import utcnow
from app.services import audit_service
from app.services.common import (  # noqa: F401  保留拆分前可导入名
    estimate_total,
    normalize_acceptance,
    normalize_estimate,
)

from .access import ensure_editable, require_project, require_project_access, touch_project
from .estimate import _validate_greenfield_estimate, compute_estimate, validate_variant_config
from .greenfield import (
    create_greenfield_requirement as _create_greenfield_requirement,
)
from .greenfield import (
    require_estimate_edit,
)
from .requirements_dependencies import _attach_dependencies


def _create_requirement(
    session: Session, actor: Actor, project_id: str, payload
) -> ProjectRequirement:
    require_project_access(session, project_id, actor)
    ensure_editable(session, project_id, actor.tenant_id)
    origin = getattr(payload, "origin", "reuse") or "reuse"
    custom_module_path = getattr(payload, "custom_module_path", None)
    description = getattr(payload, "description", None)
    atom_version_id = getattr(payload, "atom_version_id", None)

    if origin == "greenfield":
        return _create_greenfield_requirement(
            session, actor, project_id, payload, custom_module_path, description
        )

    if not atom_version_id:
        raise bad_request("ATOM_VERSION_REQUIRED", "标准复用项必须指定 atom_version_id")
    if not payload.code:
        raise bad_request("REQUIREMENT_CODE_REQUIRED", "需求编码不能为空")
    version = session.get(AtomVersion, atom_version_id)
    if version is None or version.tenant_id != actor.tenant_id:
        raise not_found("atom_version", atom_version_id)
    if session.exec(
        select(ProjectRequirement).where(
            ProjectRequirement.project_id == project_id,
            ProjectRequirement.code == payload.code,
        )
    ).first():
        raise conflict("REQUIREMENT_CODE_EXISTS", f"Requirement code exists: {payload.code}")

    derived = None
    if payload.derived_variant_id:
        derived = session.get(RequirementVariant, payload.derived_variant_id)
        if derived is None or derived.tenant_id != actor.tenant_id:
            raise not_found("requirement_variant", payload.derived_variant_id)
        if derived.base_atom_version_id != version.id:
            raise bad_request(
                "VARIANT_BASE_MISMATCH",
                "Derived variant base does not match the pinned atom version",
            )

    validate_variant_config(session, version, payload.variant_config)
    estimate = compute_estimate(session, version, payload.variant_config, derived)
    atom = session.get(Atom, version.atom_id)
    name = payload.name or (f"{atom.name} · {version.semver}" if atom else version.statement[:80])
    requirement = ProjectRequirement(
        tenant_id=actor.tenant_id,
        project_id=project_id,
        code=payload.code,
        name=name,
        atom_version_id=version.id,
        origin=origin,
        custom_module_path=custom_module_path,
        description=description,
        derived_variant_id=payload.derived_variant_id,
        variant_config=payload.variant_config,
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
            "code": payload.code,
            "origin": origin,
            "atom_version_id": version.id,
            "estimate": estimate,
        },
    )
    session.flush()
    return requirement


def add_requirement(
    session: Session, actor: Actor, project_id: str, payload, *, commit: bool = True
) -> ProjectRequirement:
    requirement = _create_requirement(session, actor, project_id, payload)
    touch_project(session, project_id, actor.tenant_id)
    if commit:
        session.commit()
        session.refresh(requirement)
    return requirement


def add_requirement_bundle(
    session: Session, actor: Actor, project_id: str, payload
) -> tuple[ProjectRequirement, list[dict[str, Any]]]:
    """Create the main requirement plus explicitly selected/auto-included dependencies."""
    requirement = _create_requirement(session, actor, project_id, payload)
    added = _attach_dependencies(session, actor, project_id, requirement, payload)
    touch_project(session, project_id, actor.tenant_id)
    session.commit()
    session.refresh(requirement)
    return requirement, added


def list_requirements(
    session: Session, project_id: str, tenant_id: str
) -> list[ProjectRequirement]:
    require_project(session, project_id, tenant_id)
    return list(
        session.exec(
            select(ProjectRequirement)
            .where(
                ProjectRequirement.project_id == project_id,
                ProjectRequirement.tenant_id == tenant_id,
            )
            .order_by(col(ProjectRequirement.created_at))
        ).all()
    )


def _apply_variant_config(
    session: Session, actor: Actor, requirement: ProjectRequirement, payload
) -> None:
    if requirement.atom_version_id is None:
        if payload.variant_config:
            raise bad_request(
                "GREENFIELD_NO_VARIANT_CONFIG",
                "库外共创项不支持变体槽位配置",
            )
        return
    version = session.get(AtomVersion, requirement.atom_version_id)
    if version is None or version.tenant_id != actor.tenant_id:
        raise not_found("atom_version", requirement.atom_version_id)
    validate_variant_config(session, version, requirement.variant_config)
    derived = (
        session.get(RequirementVariant, requirement.derived_variant_id)
        if requirement.derived_variant_id
        else None
    )
    requirement.estimate = compute_estimate(session, version, requirement.variant_config, derived)


def update_requirement(
    session: Session,
    actor: Actor,
    project_id: str,
    requirement_id: str,
    payload,
    *,
    estimate_source: str = "manual",
) -> ProjectRequirement:
    require_project_access(session, project_id, actor)
    ensure_editable(session, project_id, actor.tenant_id)
    requirement = session.get(ProjectRequirement, requirement_id)
    if (
        requirement is None
        or requirement.tenant_id != actor.tenant_id
        or requirement.project_id != project_id
    ):
        raise not_found("project_requirement", requirement_id)
    before = {
        "name": requirement.name,
        "priority": requirement.priority,
        "status": requirement.status,
        "variant_config": requirement.variant_config,
        "estimate": requirement.estimate,
    }
    for field in (
        "name",
        "priority",
        "role",
        "terminal",
        "layer",
        "page_name",
        "backend_dependencies",
        "status",
        "custom_module_path",
        "description",
        "variant_config",
        "project_rules",
        "exclusions",
    ):
        value = getattr(payload, field, None)
        if value is not None:
            setattr(requirement, field, value)
    if payload.acceptance_overrides is not None:
        # 验收覆盖统一归一化：导出与快照才能拿到一致的 seq/scenario/then。
        requirement.acceptance_overrides = normalize_acceptance(payload.acceptance_overrides)
    if payload.variant_config is not None:
        _apply_variant_config(session, actor, requirement, payload)
    if getattr(payload, "estimate", None) is not None:
        # estimate_source="ai" 只给采纳 AI 修改提议的受控路径；其余一律要工时权限。
        if estimate_source != "ai":
            require_estimate_edit(actor)
        requirement.estimate = _validate_greenfield_estimate(payload.estimate)
    requirement.updated_at = utcnow()
    session.add(requirement)
    audit_service.record(
        session,
        actor,
        object_type="project_requirement",
        object_id=requirement.id,
        action="updated",
        before=before,
        after={
            "name": requirement.name,
            "priority": requirement.priority,
            "status": requirement.status,
            "variant_config": requirement.variant_config,
            "estimate": requirement.estimate,
        },
    )
    touch_project(session, project_id, actor.tenant_id)
    session.commit()
    session.refresh(requirement)
    return requirement


def remove_requirement(
    session: Session, actor: Actor, project_id: str, requirement_id: str
) -> ProjectRequirement:
    require_project_access(session, project_id, actor)
    ensure_editable(session, project_id, actor.tenant_id)
    requirement = session.get(ProjectRequirement, requirement_id)
    if (
        requirement is None
        or requirement.tenant_id != actor.tenant_id
        or requirement.project_id != project_id
    ):
        raise not_found("project_requirement", requirement_id)
    if requirement.status != "excluded":
        requirement.status = "excluded"
        requirement.updated_at = utcnow()
        session.add(requirement)
        audit_service.record(
            session,
            actor,
            object_type="project_requirement",
            object_id=requirement.id,
            action="excluded",
            before={"status": "included"},
            after={"status": "excluded"},
        )
        touch_project(session, project_id, actor.tenant_id)
        session.commit()
        session.refresh(requirement)
    return requirement
