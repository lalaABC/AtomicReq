"""原子本体写入：创建草稿、更新元数据、归档与草稿态流转。

从 atom_service 拆出（行数与职责治理）：这里只负责原子及其版本草稿的落库，
版本发布与废弃在 atom_version_service。
"""

from datetime import UTC, datetime
from typing import Literal

from fastapi import HTTPException
from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import Atom, AtomFamily, AtomVersion
from app.services import audit_service
from app.services.atom_quality import quality_checks
from app.services.atom_version_service import (
    require_atom,
    sync_acceptance,
    version_payload,
)
from app.services.common import canonical_hash, validate_semver


def create_atom(session: Session, actor: Actor, payload) -> Atom:
    atom = add_atom_draft(session, actor, payload)
    session.commit()
    session.refresh(atom)
    return atom


def _code_exists(code: str) -> HTTPException:
    return conflict(
        "ATOM_CODE_EXISTS",
        f"Atom code already exists: {code}",
        details={"field": "code", "next_action": "edit_code"},
    )


def add_atom_draft(session: Session, actor: Actor, payload) -> Atom:
    """Stage the draft, its version, search projection and audit in the caller transaction."""
    code = payload.code.upper()
    if session.exec(
        select(Atom).where(Atom.tenant_id == actor.tenant_id, Atom.code == code)
    ).first():
        raise _code_exists(code)
    try:
        validate_semver(payload.semver)
    except ValueError as exc:
        raise bad_request("INVALID_SEMVER", str(exc)) from exc

    if payload.family_id:
        family = session.get(AtomFamily, payload.family_id)
        if family is None or family.tenant_id != actor.tenant_id or family.status != "active":
            raise not_found("atom_family", payload.family_id)
    if payload.module_id:
        module = session.get(AtomFamily, payload.module_id)
        if module is None or module.tenant_id != actor.tenant_id or module.status != "active":
            raise not_found("atom_family", payload.module_id)
        if module.kind != "business_module":
            raise bad_request("MODULE_INVALID", "module_id must reference a business module")

    atom = Atom(
        tenant_id=actor.tenant_id,
        code=code,
        name=payload.name,
        aliases=payload.aliases,
        tags=payload.tags,
        owner_id=payload.owner_id or actor.id,
        family_id=payload.family_id or payload.module_id,
        module_id=payload.module_id,
        domain=payload.domain,
        module_path=payload.module_path or "未分类",
        reuse_scope=payload.reuse_scope,
        stability=payload.stability,
        complexity=payload.complexity,
        quality_score=0.0,
        status="draft",
    )
    session.add(atom)
    try:
        session.flush()
    except IntegrityError as exc:
        violation = exc.orig
        if (
            isinstance(violation, UniqueViolation)
            and violation.diag.table_name == "atom"
            and violation.diag.constraint_name == "uq_atom_tenant_code"
        ):
            session.rollback()
            raise _code_exists(code) from exc
        raise

    version = AtomVersion(
        tenant_id=actor.tenant_id,
        atom_id=atom.id,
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
        created_by=actor.id,
    )
    version.content_hash = canonical_hash(version_payload(version))
    session.add(version)
    session.flush()

    atom.current_version_id = version.id
    session.add(atom)
    sync_acceptance(session, version, payload.acceptance)
    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, atom.id)
    audit_service.record(
        session,
        actor,
        object_type="atom",
        object_id=atom.id,
        action="created",
        after={"code": atom.code, "name": atom.name, "version": version.semver},
    )
    return atom


def _validate_family(session: Session, actor: Actor, family_id: str | None) -> None:
    if not family_id:
        return
    family = session.get(AtomFamily, family_id)
    if family is None or family.tenant_id != actor.tenant_id or family.status != "active":
        raise not_found("atom_family", family_id)


def _validate_module(session: Session, actor: Actor, module_id: str | None) -> None:
    if not module_id:
        return
    module = session.get(AtomFamily, module_id)
    if module is None or module.tenant_id != actor.tenant_id or module.status != "active":
        raise not_found("atom_family", module_id)
    if module.kind != "business_module":
        raise bad_request("MODULE_INVALID", "module_id must reference a business module")


def update_atom_metadata(session: Session, actor: Actor, atom_id: str, payload) -> Atom:
    atom = require_atom(session, atom_id, actor.tenant_id)
    before = {
        "name": atom.name,
        "aliases": atom.aliases,
        "family_id": atom.family_id,
        "module_id": atom.module_id,
        "domain": atom.domain,
        "module_path": atom.module_path,
        "owner_id": atom.owner_id,
    }
    if payload.family_id is not None:
        _validate_family(session, actor, payload.family_id)
        atom.family_id = payload.family_id
    if payload.module_id is not None:
        _validate_module(session, actor, payload.module_id)
        atom.module_id = payload.module_id
    for field in (
        "name",
        "aliases",
        "tags",
        "domain",
        "module_path",
        "owner_id",
        "reuse_scope",
        "stability",
        "complexity",
    ):
        value = getattr(payload, field)
        if value is not None:
            setattr(atom, field, value)
    atom.updated_at = datetime.now(UTC)
    if atom.current_version_id:
        current = session.get(AtomVersion, atom.current_version_id)
        if current is not None:
            atom.quality_score, _ = quality_checks(session, atom, current)
    session.add(atom)
    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, atom.id)
    audit_service.record(
        session,
        actor,
        object_type="atom",
        object_id=atom.id,
        action="updated",
        before=before,
        after={
            "name": atom.name,
            "aliases": atom.aliases,
            "family_id": atom.family_id,
            "module_id": atom.module_id,
            "domain": atom.domain,
            "module_path": atom.module_path,
            "owner_id": atom.owner_id,
        },
    )
    session.commit()
    session.refresh(atom)
    return atom


def archive_atom(session: Session, actor: Actor, atom_id: str) -> Atom:
    atom = require_atom(session, atom_id, actor.tenant_id)
    if atom.status == "archived":
        return atom
    stage_draft_lifecycle(session, actor, atom, status="archived")
    session.commit()
    session.refresh(atom)
    return atom


def stage_draft_lifecycle(
    session: Session, actor: Actor, atom: Atom, *, status: Literal["archived", "draft"]
):
    """Stage the asset, search projection and audit together for the caller's commit."""
    atom.status = status
    atom.updated_at = datetime.now(UTC)
    session.add(atom)
    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, atom.id)
    return audit_service.record(
        session,
        actor,
        object_type="atom",
        object_id=atom.id,
        action="archived" if status == "archived" else "restored",
        after={"code": atom.code, "name": atom.name},
    )
