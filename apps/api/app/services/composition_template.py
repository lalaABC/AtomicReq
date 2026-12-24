from datetime import UTC, datetime

from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import Atom, AtomVersion, CompositionItem, CompositionTemplate
from app.services import audit_service


def _require_template(session: Session, template_id: str, tenant_id: str) -> CompositionTemplate:
    template = session.get(CompositionTemplate, template_id)
    if template is None or template.tenant_id != tenant_id:
        raise not_found("composition_template", template_id)
    return template


def _resolve_item(session: Session, actor: Actor, atom_version_id: str) -> tuple[Atom, AtomVersion]:
    version = session.get(AtomVersion, atom_version_id)
    if version is None or version.tenant_id != actor.tenant_id:
        raise not_found("atom_version", atom_version_id)
    if version.status != "published":
        raise bad_request(
            "TEMPLATE_REQUIRES_PUBLISHED_VERSION",
            f"Template item must pin a published atom version: {atom_version_id}",
        )
    atom = session.get(Atom, version.atom_id)
    if atom is None or atom.tenant_id != actor.tenant_id:
        raise not_found("atom", version.atom_id)
    return atom, version


def _add_item(
    session: Session, actor: Actor, template: CompositionTemplate, payload
) -> CompositionItem:
    atom, version = _resolve_item(session, actor, payload.atom_version_id)
    if payload.group_type == "alternative" and not payload.group_key:
        raise bad_request("GROUP_KEY_REQUIRED", "Alternative items need a group_key")
    existing = session.exec(
        select(CompositionItem).where(
            CompositionItem.template_id == template.id,
            CompositionItem.atom_version_id == version.id,
            CompositionItem.group_key == payload.group_key,
        )
    ).first()
    if existing is not None:
        raise conflict(
            "COMPOSITION_ITEM_EXISTS",
            f"Item already exists in template: {atom.code} {version.semver}",
        )
    item = CompositionItem(
        template_id=template.id,
        atom_id=atom.id,
        atom_version_id=version.id,
        group_key=payload.group_key,
        group_type=payload.group_type,
        is_default=payload.is_default,
        variant_config=payload.variant_config,
        quantity=payload.quantity,
        sort_order=payload.sort_order,
        notes=payload.notes,
    )
    session.add(item)
    return item


def create_template(session: Session, actor: Actor, payload) -> CompositionTemplate:
    code = payload.code.strip().upper()
    if session.exec(
        select(CompositionTemplate).where(
            CompositionTemplate.tenant_id == actor.tenant_id,
            CompositionTemplate.code == code,
        )
    ).first():
        raise conflict("TEMPLATE_CODE_EXISTS", f"Template code already exists: {code}")
    template = CompositionTemplate(
        tenant_id=actor.tenant_id,
        code=code,
        name=payload.name,
        description=payload.description,
        version=payload.version,
        status=payload.status,
    )
    session.add(template)
    session.flush()
    for item in payload.items:
        _add_item(session, actor, template, item)
    audit_service.record(
        session,
        actor,
        object_type="composition_template",
        object_id=template.id,
        action="created",
        after={"code": code, "name": payload.name, "items": len(payload.items)},
    )
    session.commit()
    session.refresh(template)
    return template


def update_template(
    session: Session, actor: Actor, template_id: str, payload
) -> CompositionTemplate:
    template = _require_template(session, template_id, actor.tenant_id)
    before = {
        "name": template.name,
        "description": template.description,
        "version": template.version,
        "status": template.status,
    }
    for field in ("name", "description", "version", "status"):
        value = getattr(payload, field)
        if value is not None:
            setattr(template, field, value)
    template.updated_at = datetime.now(UTC)
    session.add(template)
    audit_service.record(
        session,
        actor,
        object_type="composition_template",
        object_id=template.id,
        action="updated",
        before=before,
        after={
            "name": template.name,
            "description": template.description,
            "version": template.version,
            "status": template.status,
        },
    )
    session.commit()
    session.refresh(template)
    return template


def archive_template(session: Session, actor: Actor, template_id: str) -> CompositionTemplate:
    template = _require_template(session, template_id, actor.tenant_id)
    template.status = "archived"
    template.updated_at = datetime.now(UTC)
    session.add(template)
    audit_service.record(
        session,
        actor,
        object_type="composition_template",
        object_id=template.id,
        action="archived",
    )
    session.commit()
    session.refresh(template)
    return template
