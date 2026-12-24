"""原子版本之间的依赖关系：新增、列出与删除。

从 atom_service 拆出（行数与职责治理）：写操作走调用方事务提交并发审计。
"""

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import Atom, AtomDependency, AtomVersion
from app.services import audit_service
from app.services.atom_version_service import require_atom, require_version


def add_dependency(session: Session, actor: Actor, atom_id: str, payload) -> AtomDependency:
    atom = require_atom(session, atom_id, actor.tenant_id)
    source = require_version(session, payload.source_version_id, actor.tenant_id)
    if source.atom_id != atom.id:
        raise bad_request("DEPENDENCY_SOURCE_MISMATCH", "source_version_id does not belong to atom")
    target = session.get(Atom, payload.target_atom_id)
    if target is None or target.tenant_id != actor.tenant_id:
        raise not_found("atom", payload.target_atom_id)
    if payload.target_version_id:
        target_version = require_version(session, payload.target_version_id, actor.tenant_id)
        if target_version.atom_id != target.id:
            raise bad_request(
                "DEPENDENCY_TARGET_MISMATCH",
                "target_version_id does not belong to target atom",
            )
    existing = session.exec(
        select(AtomDependency).where(
            AtomDependency.source_version_id == source.id,
            AtomDependency.target_atom_id == target.id,
            AtomDependency.target_version_id == payload.target_version_id,
            AtomDependency.type == payload.type,
        )
    ).first()
    if existing is not None:
        raise conflict("DEPENDENCY_EXISTS", "Dependency already exists")
    dependency = AtomDependency(
        source_version_id=source.id,
        target_atom_id=target.id,
        target_version_id=payload.target_version_id,
        type=payload.type,
        condition=payload.condition,
        strength=payload.strength,
        auto_include=payload.auto_include,
        rationale=payload.rationale,
    )
    session.add(dependency)
    audit_service.record(
        session,
        actor,
        object_type="atom_dependency",
        object_id=dependency.id,
        action="created",
        after={
            "source_version_id": source.id,
            "target_atom_id": target.id,
            "type": payload.type,
            "strength": payload.strength,
            "auto_include": payload.auto_include,
        },
    )
    session.commit()
    session.refresh(dependency)
    return dependency


def list_dependencies(session: Session, atom_id: str, tenant_id: str) -> list[dict[str, Any]]:
    require_atom(session, atom_id, tenant_id)
    version_ids = [
        row.id
        for row in session.exec(select(AtomVersion).where(AtomVersion.atom_id == atom_id)).all()
    ]
    if not version_ids:
        return []
    dependencies = session.exec(
        select(AtomDependency).where(col(AtomDependency.source_version_id).in_(version_ids))
    ).all()
    result = []
    for dependency in dependencies:
        target = session.get(Atom, dependency.target_atom_id)
        target_version = (
            session.get(AtomVersion, dependency.target_version_id)
            if dependency.target_version_id
            else None
        )
        result.append(
            {
                "id": dependency.id,
                "source_version_id": dependency.source_version_id,
                "target_atom_id": dependency.target_atom_id,
                "target_atom_code": target.code if target else None,
                "target_atom_name": target.name if target else None,
                "target_version_id": dependency.target_version_id,
                "target_semver": target_version.semver if target_version else None,
                "type": dependency.type,
                "condition": dependency.condition,
                "status": dependency.status,
                "strength": dependency.strength,
                "auto_include": dependency.auto_include,
                "source": dependency.source,
                "rationale": dependency.rationale,
            }
        )
    return result


def delete_dependency(session: Session, actor: Actor, dependency_id: str) -> None:
    dependency = session.get(AtomDependency, dependency_id)
    if dependency is None:
        raise not_found("atom_dependency", dependency_id)
    source = require_version(session, dependency.source_version_id, actor.tenant_id)
    require_atom(session, source.atom_id, actor.tenant_id)
    session.delete(dependency)
    audit_service.record(
        session,
        actor,
        object_type="atom_dependency",
        object_id=dependency.id,
        action="deleted",
    )
    session.commit()
