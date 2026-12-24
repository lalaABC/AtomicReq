"""原子与能力模板绑定关系的增删改查、审核与主绑定归一。

从 capability_service 拆出（行数与职责治理）：绑定记录本身的操作。
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast

from sqlalchemy import ColumnElement, func
from sqlmodel import Session, col, delete, select

from app.core.errors import bad_request, conflict, not_found
from app.models import Atom, AtomCapabilityBinding
from app.schemas.capability import (
    AtomCapabilityBindingCreate,
    AtomCapabilityBindingUpdate,
)
from app.services.capability_templates import get_template


def create_binding(
    session: Session,
    tenant_id: str,
    payload: AtomCapabilityBindingCreate,
) -> AtomCapabilityBinding:
    atom = session.get(Atom, payload.atom_id)
    if atom is None or atom.tenant_id != tenant_id:
        raise not_found("atom", payload.atom_id)
    template = get_template(session, tenant_id, payload.template_id)
    existing = session.exec(
        select(AtomCapabilityBinding).where(
            AtomCapabilityBinding.atom_id == payload.atom_id,
            AtomCapabilityBinding.template_id == payload.template_id,
            AtomCapabilityBinding.object_type == payload.object_type,
        )
    ).first()
    if existing is not None:
        raise conflict(
            "ATOM_CAPABILITY_BINDING_EXISTS",
            "Binding already exists for this atom/template/object",
        )
    if payload.is_primary:
        existing_primary = session.exec(
            select(AtomCapabilityBinding).where(
                AtomCapabilityBinding.tenant_id == tenant_id,
                AtomCapabilityBinding.atom_id == payload.atom_id,
                col(AtomCapabilityBinding.is_primary).is_(True),
                AtomCapabilityBinding.status != "rejected",
            )
        ).first()
        if existing_primary is not None:
            raise conflict(
                "PRIMARY_BINDING_EXISTS",
                "Atom already has a primary capability binding",
            )
    binding = AtomCapabilityBinding(
        tenant_id=tenant_id,
        template_version_id=payload.template_version_id or template.current_version_id,
        **payload.model_dump(exclude={"template_version_id"}),
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, payload.atom_id)
    session.commit()
    return binding


def reset_bindings(session: Session, tenant_id: str, *, commit: bool = True) -> int:
    """Remove capability-binding metadata only; atoms and versions never change."""
    count = session.exec(
        select(func.count())
        .select_from(AtomCapabilityBinding)
        .where(AtomCapabilityBinding.tenant_id == tenant_id)
    ).one()
    session.exec(
        delete(AtomCapabilityBinding).where(
            cast(ColumnElement[bool], AtomCapabilityBinding.tenant_id == tenant_id)
        )
    )
    if commit:
        session.commit()
    return int(count)


def normalize_primary_bindings(
    session: Session, tenant_id: str, *, commit: bool = True
) -> dict[str, int]:
    rows = list(
        session.exec(
            select(AtomCapabilityBinding)
            .where(
                AtomCapabilityBinding.tenant_id == tenant_id,
                AtomCapabilityBinding.status != "rejected",
            )
            .order_by(
                AtomCapabilityBinding.atom_id,
                col(AtomCapabilityBinding.confidence).desc(),
                col(AtomCapabilityBinding.created_at),
                col(AtomCapabilityBinding.id),
            )
        ).all()
    )
    seen: set[str] = set()
    changed = 0
    for row in rows:
        should_be_primary = row.atom_id not in seen
        if row.is_primary != should_be_primary:
            row.is_primary = should_be_primary
            row.updated_at = datetime.now(UTC)
            session.add(row)
            changed += 1
        seen.add(row.atom_id)
    if commit:
        session.commit()
    return {"bindings": len(rows), "changed": changed}


def list_bindings(
    session: Session,
    tenant_id: str,
    *,
    template_id: str | None = None,
    atom_id: str | None = None,
    object_type: str | None = None,
    status: str | None = None,
) -> list[AtomCapabilityBinding]:
    statement = select(AtomCapabilityBinding).where(AtomCapabilityBinding.tenant_id == tenant_id)
    if template_id:
        statement = statement.where(AtomCapabilityBinding.template_id == template_id)
    if atom_id:
        statement = statement.where(AtomCapabilityBinding.atom_id == atom_id)
    if object_type:
        statement = statement.where(AtomCapabilityBinding.object_type == object_type)
    if status:
        statement = statement.where(AtomCapabilityBinding.status == status)
    return list(session.exec(statement.order_by(col(AtomCapabilityBinding.confidence).desc())))


def review_binding(
    session: Session,
    tenant_id: str,
    binding_id: str,
    *,
    decision: str,
    reviewer_id: str,
    note: str | None = None,
) -> AtomCapabilityBinding:
    binding = session.get(AtomCapabilityBinding, binding_id)
    if binding is None or binding.tenant_id != tenant_id:
        raise not_found("atom_capability_binding", binding_id)
    if decision not in {"approve", "reject"}:
        raise bad_request("INVALID_DECISION", "decision must be approve or reject")
    if decision == "approve":
        binding.status = "active"
        binding.review_status = "approved"
    else:
        binding.status = "rejected"
        binding.review_status = "rejected"
    binding.review_note = note
    binding.reviewed_by = reviewer_id
    binding.reviewed_at = datetime.now(UTC)
    session.add(binding)
    session.commit()
    session.refresh(binding)
    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, binding.atom_id)
    session.commit()
    return binding


def update_binding(
    session: Session,
    tenant_id: str,
    binding_id: str,
    payload: AtomCapabilityBindingUpdate,
) -> AtomCapabilityBinding:
    binding = session.get(AtomCapabilityBinding, binding_id)
    if binding is None or binding.tenant_id != tenant_id:
        raise not_found("atom_capability_binding", binding_id)
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("is_primary") is True:
        other_primary = session.exec(
            select(AtomCapabilityBinding).where(
                AtomCapabilityBinding.tenant_id == tenant_id,
                AtomCapabilityBinding.atom_id == binding.atom_id,
                AtomCapabilityBinding.id != binding.id,
                col(AtomCapabilityBinding.is_primary).is_(True),
                AtomCapabilityBinding.status != "rejected",
            )
        ).first()
        if other_primary is not None:
            raise conflict(
                "PRIMARY_BINDING_EXISTS",
                "Atom already has a primary capability binding",
            )
    for field, value in changes.items():
        if value is not None:
            setattr(binding, field, value)
    session.add(binding)
    session.commit()
    session.refresh(binding)
    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, binding.atom_id)
    session.commit()
    return binding
