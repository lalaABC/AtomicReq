"""原子版本：载荷快照、验收同步与草稿/发布/废弃/删除生命周期。

从 atom_service 拆出（行数与职责治理）：版本写库、审计与搜索投影都在这里。
"""

from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import (
    AcceptanceCriterion,
    Atom,
    AtomVersion,
    CompositionItem,
    ProjectRequirement,
    VariantOption,
)
from app.services import audit_service
from app.services.atom_quality import quality_checks
from app.services.common import canonical_hash, validate_semver


def version_payload(version: AtomVersion) -> dict[str, Any]:
    return {
        "statement": version.statement,
        "scope": version.scope,
        "content": version.content,
        "rules": version.rules,
        "exclusions": version.exclusions,
        "estimate": version.estimate,
        "acceptance": version.acceptance,
    }


def sync_acceptance(session: Session, version: AtomVersion, items: list[dict[str, Any]]) -> None:
    existing = session.exec(
        select(AcceptanceCriterion).where(
            AcceptanceCriterion.owner_type == "atom_version",
            AcceptanceCriterion.owner_id == version.id,
        )
    ).all()
    for row in existing:
        session.delete(row)
    for index, item in enumerate(items, start=1):
        session.add(
            AcceptanceCriterion(
                owner_type="atom_version",
                owner_id=version.id,
                seq=int(item.get("seq") or index),
                scenario=str(item.get("scenario") or item.get("title") or "验收场景"),
                given=item.get("given"),
                when=item.get("when"),
                then=item.get("then"),
                variant_condition=item.get("variant_condition"),
                category=str(item.get("category") or "main"),
            )
        )
    version.acceptance = items


def has_acceptance(session: Session, version: AtomVersion) -> bool:
    if version.acceptance:
        return True
    count = session.exec(
        select(AcceptanceCriterion).where(
            AcceptanceCriterion.owner_type == "atom_version",
            AcceptanceCriterion.owner_id == version.id,
        )
    ).first()
    return count is not None


def latest_published_version(session: Session, atom_id: str) -> AtomVersion | None:
    return session.exec(
        select(AtomVersion)
        .where(AtomVersion.atom_id == atom_id, AtomVersion.status == "published")
        .order_by(col(AtomVersion.published_at).desc(), col(AtomVersion.created_at).desc())
    ).first()


def require_atom(session: Session, atom_id: str, tenant_id: str) -> Atom:
    atom = session.get(Atom, atom_id)
    if atom is None or atom.tenant_id != tenant_id:
        raise not_found("atom", atom_id)
    return atom


def require_version(session: Session, version_id: str, tenant_id: str) -> AtomVersion:
    version = session.get(AtomVersion, version_id)
    if version is None or version.tenant_id != tenant_id:
        raise not_found("atom_version", version_id)
    return version


def create_version(session: Session, actor: Actor, atom_id: str, payload) -> AtomVersion:
    atom = require_atom(session, atom_id, actor.tenant_id)
    try:
        validate_semver(payload.semver)
    except ValueError as exc:
        raise bad_request("INVALID_SEMVER", str(exc)) from exc
    if session.exec(
        select(AtomVersion).where(
            AtomVersion.atom_id == atom_id, AtomVersion.semver == payload.semver
        )
    ).first():
        raise conflict("VERSION_EXISTS", f"Version already exists: {payload.semver}")

    supersedes_id = payload.supersedes_id or atom.current_version_id
    version = AtomVersion(
        tenant_id=actor.tenant_id,
        atom_id=atom_id,
        semver=payload.semver,
        status="draft",
        statement=payload.statement,
        scope=payload.scope,
        content=payload.content,
        rules=payload.rules,
        exclusions=payload.exclusions,
        estimate=payload.estimate,
        acceptance=payload.acceptance,
        content_hash="",
        supersedes_id=supersedes_id,
        created_by=actor.id,
    )
    version.content_hash = canonical_hash(version_payload(version))
    session.add(version)
    session.flush()
    atom.current_version_id = version.id
    atom.updated_at = datetime.now(UTC)
    session.add(atom)
    sync_acceptance(session, version, payload.acceptance)
    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, atom_id)
    audit_service.record(
        session,
        actor,
        object_type="atom_version",
        object_id=version.id,
        action="created",
        after={"atom_id": atom_id, "semver": version.semver},
    )
    session.commit()
    session.refresh(version)
    return version


def update_version(session: Session, actor: Actor, version_id: str, payload) -> AtomVersion:
    version = require_version(session, version_id, actor.tenant_id)
    if version.status not in {"draft", "review"}:
        raise conflict(
            "VERSION_IMMUTABLE",
            f"Version {version.semver} is {version.status}; create a new version instead",
        )
    before = version_payload(version)
    for field in ("statement", "scope", "content", "rules", "exclusions", "estimate", "acceptance"):
        value = getattr(payload, field)
        if value is not None:
            setattr(version, field, value)
    if payload.acceptance is not None:
        sync_acceptance(session, version, payload.acceptance)
    version.content_hash = canonical_hash(version_payload(version))
    session.add(version)
    atom = session.get(Atom, version.atom_id)
    if atom is not None:
        atom.updated_at = datetime.now(UTC)
        session.add(atom)
    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, version.atom_id)
    audit_service.record(
        session,
        actor,
        object_type="atom_version",
        object_id=version.id,
        action="updated",
        before=before,
        after=version_payload(version),
    )
    session.commit()
    session.refresh(version)
    return version


def publish_version(session: Session, actor: Actor, version_id: str) -> AtomVersion:
    version = require_version(session, version_id, actor.tenant_id)
    if version.status == "published":
        return version
    if version.status == "deprecated":
        raise conflict("VERSION_DEPRECATED", "A deprecated version cannot be published again")
    if not version.statement.strip():
        raise conflict("VERSION_INCOMPLETE", "Statement is required before publishing")
    if not has_acceptance(session, version):
        raise conflict(
            "VERSION_INCOMPLETE",
            "At least one acceptance criterion is required before publishing",
        )

    atom = session.get(Atom, version.atom_id)
    if atom is None or atom.tenant_id != actor.tenant_id:
        raise not_found("atom", version.atom_id)

    score, checks = quality_checks(session, atom, version)
    blocking = [item["label"] for item in checks if item["blocking"] and not item["passed"]]
    if blocking:
        raise conflict(
            "VERSION_INCOMPLETE",
            "发布前缺少必填项：" + "、".join(blocking),
        )
    atom.quality_score = score

    version.status = "published"
    version.published_at = datetime.now(UTC)
    version.published_by = actor.id
    version.content_hash = canonical_hash(version_payload(version))
    session.add(version)

    atom.status = "published"
    atom.current_version_id = version.id
    atom.updated_at = datetime.now(UTC)
    session.add(atom)

    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, atom.id)
    audit_service.record(
        session,
        actor,
        object_type="atom_version",
        object_id=version.id,
        action="published",
        after={"atom_id": atom.id, "semver": version.semver, "hash": version.content_hash},
    )
    session.commit()
    session.refresh(version)
    return version


def deprecate_version(session: Session, actor: Actor, version_id: str) -> AtomVersion:
    version = require_version(session, version_id, actor.tenant_id)
    version.status = "deprecated"
    session.add(version)
    atom = session.get(Atom, version.atom_id)
    if atom and atom.current_version_id == version.id:
        atom.status = "deprecated"
        atom.updated_at = datetime.now(UTC)
        session.add(atom)
    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, version.atom_id)
    audit_service.record(
        session,
        actor,
        object_type="atom_version",
        object_id=version.id,
        action="deprecated",
        after={"atom_id": version.atom_id, "semver": version.semver},
    )
    session.commit()
    session.refresh(version)
    return version


def delete_version(session: Session, actor: Actor, version_id: str) -> None:
    version = require_version(session, version_id, actor.tenant_id)
    if version.status not in {"draft", "review"}:
        raise conflict(
            "VERSION_IMMUTABLE",
            "Only draft/review versions can be deleted; published versions are immutable",
        )
    if session.exec(
        select(ProjectRequirement).where(ProjectRequirement.atom_version_id == version.id)
    ).first():
        raise conflict("VERSION_IN_USE", "Version is referenced by a project requirement")
    if session.exec(
        select(CompositionItem).where(CompositionItem.atom_version_id == version.id)
    ).first():
        raise conflict("VERSION_IN_COMPOSITION", "Version is referenced by a composition template")
    versions = session.exec(select(AtomVersion).where(AtomVersion.atom_id == version.atom_id)).all()
    if len(versions) <= 1:
        raise conflict("LAST_VERSION", "Cannot delete the only version of an atom")
    for criterion in session.exec(
        select(AcceptanceCriterion).where(
            AcceptanceCriterion.owner_type == "atom_version",
            AcceptanceCriterion.owner_id == version.id,
        )
    ).all():
        session.delete(criterion)
    for option in session.exec(
        select(VariantOption).where(VariantOption.atom_version_id == version.id)
    ).all():
        session.delete(option)
    session.delete(version)
    atom = require_atom(session, version.atom_id, actor.tenant_id)
    if atom.current_version_id == version.id:
        remaining = sorted(
            [item for item in versions if item.id != version.id],
            key=lambda item: item.created_at,
        )
        atom.current_version_id = remaining[-1].id
        atom.updated_at = datetime.now(UTC)
        session.add(atom)
    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, atom.id)
    audit_service.record(
        session,
        actor,
        object_type="atom_version",
        object_id=version.id,
        action="deleted",
        before={"atom_id": atom.id, "semver": version.semver},
    )
    session.commit()
