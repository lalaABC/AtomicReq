from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import conflict, not_found
from app.models import (
    Atom,
    AtomDependency,
    AtomVersion,
    CompositionItem,
    Project,
    ProjectRequirement,
)
from app.schemas.atom import ProjectRequirementCreate
from app.services import audit_service, project_service
from app.services.composition_template import _require_template


def _validate_dependencies(session: Session, selected_versions: list[AtomVersion]) -> None:
    version_ids = [version.id for version in selected_versions]
    atom_ids = {version.atom_id for version in selected_versions}
    dependencies = session.exec(
        select(AtomDependency).where(
            col(AtomDependency.source_version_id).in_(version_ids),
            AtomDependency.status == "active",
        )
    ).all()
    for dependency in dependencies:
        if dependency.type == "required" and dependency.target_atom_id not in atom_ids:
            target = session.get(Atom, dependency.target_atom_id)
            target_label = target.code if target else dependency.target_atom_id
            raise conflict(
                "COMPOSITION_DEPENDENCY",
                f"Missing required dependency: {target_label}",
            )
        if dependency.type == "exclusive" and dependency.target_atom_id in atom_ids:
            target = session.get(Atom, dependency.target_atom_id)
            target_label = target.code if target else dependency.target_atom_id
            raise conflict(
                "COMPOSITION_EXCLUSION",
                f"Exclusive item cannot be combined: {target_label}",
            )


def _select_items(
    items: list[CompositionItem],
    *,
    include_optional: bool,
    include_item_ids: set[str],
) -> list[CompositionItem]:
    selected: list[CompositionItem] = []
    alternatives: dict[str, list[CompositionItem]] = {}
    explicit_groups: set[str] = set()
    for item in items:
        if item.group_type == "required":
            selected.append(item)
        elif item.group_type == "optional":
            if include_optional or item.id in include_item_ids:
                selected.append(item)
        elif item.group_type == "alternative":
            if item.id in include_item_ids:
                selected.append(item)
                explicit_groups.add(item.group_key)
            else:
                alternatives.setdefault(item.group_key, []).append(item)
    for group_key, group in alternatives.items():
        if group_key in explicit_groups:
            continue
        defaults = [item for item in group if item.is_default]
        selected.append(defaults[0] if defaults else group[0])
    return selected


def instantiate_template(
    session: Session,
    actor: Actor,
    template_id: str,
    payload,
) -> dict[str, Any]:
    template = _require_template(session, template_id, actor.tenant_id)
    project = session.get(Project, payload.project_id)
    if project is None or project.tenant_id != actor.tenant_id:
        raise not_found("project", payload.project_id)

    items = session.exec(
        select(CompositionItem)
        .where(CompositionItem.template_id == template.id)
        .order_by(col(CompositionItem.sort_order), col(CompositionItem.id))
    ).all()
    selected = _select_items(
        list(items),
        include_optional=payload.include_optional,
        include_item_ids=set(payload.include_item_ids),
    )
    versions = []
    for item in selected:
        version = session.get(AtomVersion, item.atom_version_id)
        if version is None or version.tenant_id != actor.tenant_id:
            raise not_found("atom_version", item.atom_version_id)
        versions.append(version)
    _validate_dependencies(session, versions)

    prefix = (payload.code_prefix or template.code).strip()
    created: list[dict[str, Any]] = []
    skipped: list[str] = []
    for index, item in enumerate(selected, start=1):
        code = f"{prefix}-{index:02d}"
        if session.exec(
            select(ProjectRequirement).where(
                ProjectRequirement.project_id == project.id,
                ProjectRequirement.code == code,
            )
        ).first():
            skipped.append(code)
            continue
        requirement = project_service.add_requirement(
            session,
            actor,
            project.id,
            ProjectRequirementCreate(
                code=code,
                atom_version_id=item.atom_version_id,
                variant_config=item.variant_config,
            ),
        )
        created.append(
            {
                "requirement_id": requirement.id,
                "code": requirement.code,
                "atom_version_id": requirement.atom_version_id,
                "estimate": requirement.estimate,
            }
        )
    audit_service.record(
        session,
        actor,
        object_type="composition_template",
        object_id=template.id,
        action="instantiated",
        after={"project_id": project.id, "created": len(created), "skipped": skipped},
    )
    session.commit()
    return {
        "template_id": template.id,
        "project_id": project.id,
        "created": created,
        "skipped": skipped,
    }
