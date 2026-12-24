"""项目需求项依赖推导与自动附加。"""

from __future__ import annotations

from collections import deque
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import not_found
from app.models import Atom, AtomDependency, AtomVersion, ProjectRequirement
from app.services import audit_service

from .access import require_project_access
from .estimate import compute_estimate


def _latest_version_for_atom(session: Session, atom_id: str, tenant_id: str) -> AtomVersion | None:
    version = session.exec(
        select(AtomVersion)
        .where(
            AtomVersion.atom_id == atom_id,
            AtomVersion.tenant_id == tenant_id,
            AtomVersion.status == "published",
        )
        .order_by(col(AtomVersion.published_at).desc(), col(AtomVersion.created_at).desc())
    ).first()
    if version is not None:
        return version
    atom = session.get(Atom, atom_id)
    if atom is None or atom.tenant_id != tenant_id or not atom.current_version_id:
        return None
    return session.get(AtomVersion, atom.current_version_id)


def _project_atom_ids(session: Session, project_id: str, tenant_id: str) -> set[str]:
    rows = session.exec(
        select(AtomVersion.atom_id)
        .join(ProjectRequirement, col(ProjectRequirement.atom_version_id) == col(AtomVersion.id))
        .where(
            ProjectRequirement.project_id == project_id,
            ProjectRequirement.tenant_id == tenant_id,
        )
    ).all()
    return {str(row) for row in rows}


def _dependency_recommended(dependency: AtomDependency) -> bool:
    """Metadata only: the UI may show a recommendation badge, never auto-check or auto-add."""
    return bool(dependency.auto_include)


def dependency_suggestions(
    session: Session,
    tenant_id: str,
    atom_version_id: str,
    *,
    project_id: str | None = None,
    max_depth: int = 3,
) -> list[dict[str, Any]]:
    source = session.get(AtomVersion, atom_version_id)
    if source is None or source.tenant_id != tenant_id:
        raise not_found("atom_version", atom_version_id)

    included_atoms = _project_atom_ids(session, project_id, tenant_id) if project_id else set()
    queue: deque[tuple[str, int]] = deque([(source.id, 0)])
    visited_versions = {source.id}
    results: dict[str, dict[str, Any]] = {}

    while queue:
        current_version_id, depth = queue.popleft()
        dependencies = session.exec(
            select(AtomDependency)
            .where(
                AtomDependency.source_version_id == current_version_id,
                AtomDependency.status == "active",
            )
            .order_by(col(AtomDependency.strength).desc())
        ).all()
        for dependency in dependencies:
            target = session.get(Atom, dependency.target_atom_id)
            if target is None or target.tenant_id != tenant_id:
                continue
            target_version = None
            if dependency.target_version_id:
                candidate = session.get(AtomVersion, dependency.target_version_id)
                if (
                    candidate is not None
                    and candidate.tenant_id == tenant_id
                    and candidate.atom_id == target.id
                ):
                    target_version = candidate
            if target_version is None:
                target_version = _latest_version_for_atom(session, target.id, tenant_id)

            recommended = _dependency_recommended(dependency)
            item = {
                "dependency_id": dependency.id,
                "source_version_id": dependency.source_version_id,
                "target_atom_id": target.id,
                "target_atom_code": target.code,
                "target_atom_name": target.name,
                "target_version_id": target_version.id if target_version else None,
                "target_semver": target_version.semver if target_version else None,
                "target_version_status": target_version.status if target_version else None,
                "type": dependency.type,
                "strength": dependency.strength,
                "recommended": recommended,
                "auto_include": recommended,
                "condition": dependency.condition,
                "rationale": dependency.rationale,
                "depth": depth + 1,
                "available": target_version is not None,
                "already_included": target.id in included_atoms,
            }
            existing = results.get(target.id)
            if (
                existing is None
                or (recommended and not existing["recommended"])
                or item["depth"] < existing["depth"]
            ):
                results[target.id] = item
            should_traverse = (
                recommended
                or dependency.strength >= 0.8
                or dependency.type in {"required", "shared"}
            )
            if (
                should_traverse
                and target_version is not None
                and depth < max_depth
                and target_version.id not in visited_versions
            ):
                visited_versions.add(target_version.id)
                queue.append((target_version.id, depth + 1))

    return sorted(
        results.values(),
        key=lambda row: (row["depth"], -float(row["strength"]), row["target_atom_code"]),
    )


def requirement_dependency_preview(
    session: Session, actor: Actor, project_id: str, atom_version_id: str
) -> dict[str, Any]:
    require_project_access(session, project_id, actor)
    suggestions = dependency_suggestions(
        session,
        actor.tenant_id,
        atom_version_id,
        project_id=project_id,
    )
    return {
        "project_id": project_id,
        "atom_version_id": atom_version_id,
        "recommended_count": sum(
            1 for row in suggestions if row["recommended"] and not row["already_included"]
        ),
        "suggestions": suggestions,
    }


def _attach_dependencies(
    session: Session,
    actor: Actor,
    project_id: str,
    source_requirement: ProjectRequirement,
    payload,
) -> list[dict[str, Any]]:
    selected_atoms = set(getattr(payload, "include_dependency_atom_ids", []) or [])
    if not selected_atoms or not source_requirement.atom_version_id:
        return []

    suggestions = dependency_suggestions(
        session,
        actor.tenant_id,
        source_requirement.atom_version_id,
        project_id=project_id,
    )
    added: list[dict[str, Any]] = []
    for item in suggestions:
        if item["already_included"] or not item["available"]:
            continue
        if item["target_atom_id"] not in selected_atoms:
            continue

        target = session.get(Atom, item["target_atom_id"])
        target_version = session.get(AtomVersion, item["target_version_id"])
        if target is None or target_version is None:
            continue
        if session.exec(
            select(ProjectRequirement).where(
                ProjectRequirement.project_id == project_id,
                ProjectRequirement.code == target.code,
            )
        ).first():
            continue

        scope = target_version.scope or {}
        roles = scope.get("roles") or []
        terminals = scope.get("terminals") or []
        estimate = compute_estimate(session, target_version, {}, None)
        requirement = ProjectRequirement(
            tenant_id=actor.tenant_id,
            project_id=project_id,
            code=target.code,
            name=target.name,
            atom_version_id=target_version.id,
            priority=source_requirement.priority,
            role=str(roles[0]) if roles else None,
            terminal=str(terminals[0]) if terminals else None,
            estimate=estimate,
            auto_added=True,
            source_requirement_id=source_requirement.id,
            dependency_id=item["dependency_id"],
        )
        session.add(requirement)
        session.flush()
        audit_service.record(
            session,
            actor,
            object_type="project_requirement",
            object_id=requirement.id,
            action="auto_added",
            after={
                "project_id": project_id,
                "code": target.code,
                "atom_version_id": target_version.id,
                "source_requirement_id": source_requirement.id,
                "dependency_id": item["dependency_id"],
                "strength": item["strength"],
                "depth": item["depth"],
            },
        )
        added.append(
            {
                "id": requirement.id,
                "code": target.code,
                "name": target.name,
                "atom_version_id": target_version.id,
                "semver": target_version.semver,
                "dependency_id": item["dependency_id"],
                "type": item["type"],
                "strength": item["strength"],
                "depth": item["depth"],
            }
        )
    return added
