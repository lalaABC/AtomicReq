from typing import Any

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import conflict, not_found
from app.core.taxonomy import FAMILIES
from app.models import Atom, AtomFamily
from app.services import audit_service


def ensure_families(session: Session, actor: Actor) -> dict[str, AtomFamily]:
    """Create the built-in family taxonomy if missing. Idempotent."""
    result: dict[str, AtomFamily] = {}
    for code, name, module_path, description in FAMILIES:
        family = session.exec(
            select(AtomFamily).where(
                AtomFamily.tenant_id == actor.tenant_id, AtomFamily.code == code
            )
        ).first()
        if family is None:
            family = AtomFamily(
                tenant_id=actor.tenant_id,
                code=code,
                name=name,
                module_path=module_path,
                description=description,
            )
            session.add(family)
            session.flush()
        result[code] = family
    session.commit()
    return result


def create_family(session: Session, actor: Actor, payload) -> AtomFamily:
    code = payload.code.strip().upper()
    if session.exec(
        select(AtomFamily).where(AtomFamily.tenant_id == actor.tenant_id, AtomFamily.code == code)
    ).first():
        raise conflict("FAMILY_CODE_EXISTS", f"Family code already exists: {code}")
    family = AtomFamily(
        tenant_id=actor.tenant_id,
        code=code,
        name=payload.name,
        module_path=payload.module_path,
        description=payload.description,
    )
    session.add(family)
    audit_service.record(
        session,
        actor,
        object_type="atom_family",
        object_id=family.id,
        action="created",
        after={"code": code, "name": payload.name},
    )
    session.commit()
    session.refresh(family)
    return family


def list_families(
    session: Session, tenant_id: str, *, include_archived: bool = False
) -> list[dict[str, Any]]:
    statement = select(AtomFamily).where(AtomFamily.tenant_id == tenant_id)
    if not include_archived:
        statement = statement.where(AtomFamily.status == "active")
    families = session.exec(statement.order_by(AtomFamily.module_path, AtomFamily.name)).all()
    counts = dict(
        session.exec(
            select(Atom.family_id, func.count())
            .where(Atom.tenant_id == tenant_id, col(Atom.family_id).is_not(None))
            .group_by(Atom.family_id)
        ).all()
    )
    return [
        {
            "id": family.id,
            "code": family.code,
            "name": family.name,
            "module_path": family.module_path,
            "description": family.description,
            "status": family.status,
            "atom_count": int(counts.get(family.id, 0)),
        }
        for family in families
    ]


def update_family(session: Session, actor: Actor, family_id: str, payload) -> AtomFamily:
    family = session.get(AtomFamily, family_id)
    if family is None or family.tenant_id != actor.tenant_id:
        raise not_found("atom_family", family_id)
    before = {
        "name": family.name,
        "module_path": family.module_path,
        "description": family.description,
        "status": family.status,
    }
    for field in ("name", "module_path", "description", "status"):
        value = getattr(payload, field)
        if value is not None:
            setattr(family, field, value)
    session.add(family)
    audit_service.record(
        session,
        actor,
        object_type="atom_family",
        object_id=family.id,
        action="updated",
        before=before,
        after={
            "name": family.name,
            "module_path": family.module_path,
            "description": family.description,
            "status": family.status,
        },
    )
    session.commit()
    session.refresh(family)
    return family


def archive_family(session: Session, actor: Actor, family_id: str) -> AtomFamily:
    family = session.get(AtomFamily, family_id)
    if family is None or family.tenant_id != actor.tenant_id:
        raise not_found("atom_family", family_id)
    in_use = session.exec(
        select(Atom).where(
            Atom.tenant_id == actor.tenant_id,
            Atom.family_id == family_id,
            Atom.status != "archived",
        )
    ).first()
    if in_use is not None:
        raise conflict(
            "FAMILY_IN_USE",
            "Family still has active atoms; move or archive them before archiving the family",
        )
    family.status = "archived"
    session.add(family)
    audit_service.record(
        session,
        actor,
        object_type="atom_family",
        object_id=family.id,
        action="archived",
    )
    session.commit()
    session.refresh(family)
    return family
