"""原子批量操作：批量发布、归档、改标签与调整所属资产族。

从 atom_service 拆出（行数与职责治理）：逐条处理、失败回滚单条并汇总结果。
"""

from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import conflict, not_found
from app.models import Atom, AtomFamily, AtomVersion
from app.services import audit_service
from app.services.atom_quality import quality_checks
from app.services.atom_version_service import publish_version, require_atom
from app.services.atom_write_service import archive_atom


def _unique_ids(ids: list[str]) -> list[str]:
    return list(dict.fromkeys(ids))


def bulk_publish_atoms(session: Session, actor: Actor, atom_ids: list[str]) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    for atom_id in _unique_ids(atom_ids):
        try:
            atom = require_atom(session, atom_id, actor.tenant_id)
            versions = session.exec(
                select(AtomVersion)
                .where(AtomVersion.atom_id == atom.id)
                .order_by(col(AtomVersion.created_at).desc())
            ).all()
            candidate = next(
                (version for version in versions if version.status in {"draft", "review"}),
                None,
            )
            if candidate is None:
                raise conflict("NO_DRAFT_VERSION", "Atom has no draft or review version to publish")
            version = publish_version(session, actor, candidate.id)
            results.append(
                {
                    "atom_id": atom.id,
                    "ok": True,
                    "semver": version.semver,
                    "status": version.status,
                }
            )
        except HTTPException as exc:
            session.rollback()
            detail = exc.detail
            message = detail.get("message") if isinstance(detail, dict) else str(detail)
            results.append({"atom_id": atom_id, "ok": False, "error": message})
    return _bulk_summary(atom_ids, results)


def bulk_archive_atoms(session: Session, actor: Actor, atom_ids: list[str]) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    for atom_id in _unique_ids(atom_ids):
        try:
            atom = archive_atom(session, actor, atom_id)
            results.append({"atom_id": atom.id, "ok": True, "status": atom.status})
        except HTTPException as exc:
            session.rollback()
            detail = exc.detail
            message = detail.get("message") if isinstance(detail, dict) else str(detail)
            results.append({"atom_id": atom_id, "ok": False, "error": message})
    return _bulk_summary(atom_ids, results)


def bulk_update_tags(
    session: Session, actor: Actor, atom_ids: list[str], add: list[str], remove: list[str]
) -> dict[str, Any]:
    add_tags = [tag.strip() for tag in add if tag.strip()]
    remove_tags = {tag.strip() for tag in remove if tag.strip()}
    results: list[dict[str, Any]] = []
    atoms: list[Atom] = []
    for atom_id in _unique_ids(atom_ids):
        try:
            atoms.append(require_atom(session, atom_id, actor.tenant_id))
            results.append({"atom_id": atom_id, "ok": True})
        except HTTPException as exc:
            detail = exc.detail
            message = detail.get("message") if isinstance(detail, dict) else str(detail)
            results.append({"atom_id": atom_id, "ok": False, "error": message})

    from app.services.search_service_reindex import reindex_atom

    for atom in atoms:
        before = list(atom.tags)
        tags = [tag for tag in atom.tags if tag not in remove_tags]
        for tag in add_tags:
            if tag not in tags:
                tags.append(tag)
        atom.tags = tags
        atom.updated_at = datetime.now(UTC)
        if atom.current_version_id:
            current = session.get(AtomVersion, atom.current_version_id)
            if current is not None:
                atom.quality_score, _ = quality_checks(session, atom, current)
        session.add(atom)
        reindex_atom(session, atom.id)
        audit_service.record(
            session,
            actor,
            object_type="atom",
            object_id=atom.id,
            action="tags_updated",
            before={"tags": before},
            after={"tags": tags},
        )
    session.commit()
    return _bulk_summary(atom_ids, results)


def bulk_assign_family(
    session: Session, actor: Actor, atom_ids: list[str], family_id: str | None
) -> dict[str, Any]:
    family = None
    if family_id:
        family = session.get(AtomFamily, family_id)
        if family is None or family.tenant_id != actor.tenant_id or family.status != "active":
            raise not_found("atom_family", family_id)

    results: list[dict[str, Any]] = []
    atoms: list[Atom] = []
    for atom_id in _unique_ids(atom_ids):
        try:
            atoms.append(require_atom(session, atom_id, actor.tenant_id))
            results.append({"atom_id": atom_id, "ok": True})
        except HTTPException as exc:
            detail = exc.detail
            message = detail.get("message") if isinstance(detail, dict) else str(detail)
            results.append({"atom_id": atom_id, "ok": False, "error": message})
    from app.services.search_service_reindex import reindex_atom

    for atom in atoms:
        before = atom.family_id
        atom.family_id = family.id if family else None
        atom.updated_at = datetime.now(UTC)
        if atom.current_version_id:
            current = session.get(AtomVersion, atom.current_version_id)
            if current is not None:
                atom.quality_score, _ = quality_checks(session, atom, current)
        session.add(atom)
        reindex_atom(session, atom.id)
        audit_service.record(
            session,
            actor,
            object_type="atom",
            object_id=atom.id,
            action="family_updated",
            before={"family_id": before},
            after={"family_id": atom.family_id},
        )
    session.commit()
    return _bulk_summary(atom_ids, results)


def _bulk_summary(requested: list[str], results: list[dict[str, Any]]) -> dict[str, Any]:
    succeeded = sum(1 for item in results if item["ok"])
    return {
        "requested": len(_unique_ids(requested)),
        "succeeded": succeeded,
        "failed": len(results) - succeeded,
        "results": results,
    }
