from datetime import UTC, datetime

from sqlmodel import Session

from app.core.actor import Actor
from app.core.errors import not_found
from app.models import CompositionItem
from app.services import audit_service
from app.services.composition_template import _add_item, _require_template


def add_item(session: Session, actor: Actor, template_id: str, payload) -> CompositionItem:
    template = _require_template(session, template_id, actor.tenant_id)
    item = _add_item(session, actor, template, payload)
    template.updated_at = datetime.now(UTC)
    session.add(template)
    audit_service.record(
        session,
        actor,
        object_type="composition_template",
        object_id=template.id,
        action="item_added",
        after={"atom_version_id": item.atom_version_id, "group_key": item.group_key},
    )
    session.commit()
    session.refresh(item)
    return item


def remove_item(session: Session, actor: Actor, item_id: str) -> None:
    item = session.get(CompositionItem, item_id)
    if item is None:
        raise not_found("composition_item", item_id)
    template = _require_template(session, item.template_id, actor.tenant_id)
    session.delete(item)
    template.updated_at = datetime.now(UTC)
    session.add(template)
    audit_service.record(
        session,
        actor,
        object_type="composition_template",
        object_id=template.id,
        action="item_removed",
        after={"atom_version_id": item.atom_version_id, "group_key": item.group_key},
    )
    session.commit()
