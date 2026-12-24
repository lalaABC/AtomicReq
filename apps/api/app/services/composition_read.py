from typing import Any

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.models import Atom, AtomVersion, CompositionItem, CompositionTemplate
from app.services.composition_template import _require_template


def _items_with_atom(session: Session, template_id: str) -> list[dict[str, Any]]:
    items = session.exec(
        select(CompositionItem)
        .where(CompositionItem.template_id == template_id)
        .order_by(col(CompositionItem.sort_order), col(CompositionItem.id))
    ).all()
    result: list[dict[str, Any]] = []
    for item in items:
        atom = session.get(Atom, item.atom_id)
        version = session.get(AtomVersion, item.atom_version_id)
        result.append(
            {
                "id": item.id,
                "atom_id": item.atom_id,
                "atom_code": atom.code if atom else None,
                "atom_name": atom.name if atom else None,
                "atom_version_id": item.atom_version_id,
                "semver": version.semver if version else None,
                "group_key": item.group_key,
                "group_type": item.group_type,
                "is_default": item.is_default,
                "variant_config": item.variant_config,
                "quantity": item.quantity,
                "sort_order": item.sort_order,
                "notes": item.notes,
            }
        )
    return result


def list_templates(session: Session, tenant_id: str) -> list[dict[str, Any]]:
    templates = session.exec(
        select(CompositionTemplate)
        .where(
            CompositionTemplate.tenant_id == tenant_id,
            CompositionTemplate.status != "archived",
        )
        .order_by(col(CompositionTemplate.updated_at).desc())
    ).all()
    counts = dict(
        session.exec(
            select(CompositionItem.template_id, func.count()).group_by(CompositionItem.template_id)
        ).all()
    )
    return [
        {
            "id": template.id,
            "code": template.code,
            "name": template.name,
            "description": template.description,
            "version": template.version,
            "status": template.status,
            "item_count": int(counts.get(template.id, 0)),
            "updated_at": template.updated_at,
        }
        for template in templates
    ]


def get_template(session: Session, template_id: str, tenant_id: str) -> dict[str, Any]:
    template = _require_template(session, template_id, tenant_id)
    return {
        "id": template.id,
        "code": template.code,
        "name": template.name,
        "description": template.description,
        "version": template.version,
        "status": template.status,
        "items": _items_with_atom(session, template.id),
    }
