from __future__ import annotations

from typing import Any

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.core.errors import bad_request, conflict, not_found
from app.models import Atom, AtomFamily
from app.schemas.module import ModuleCreate, ModuleUpdate
from app.services.module_tree import ROOT_MODULES as ROOT_MODULES
from app.services.module_tree import SEED_MODULE_MAP as SEED_MODULE_MAP
from app.services.module_tree import bootstrap_module_tree as _bootstrap_module_tree


def _module_dict(
    row: AtomFamily, *, atom_count: int | None = None, children: list | None = None
) -> dict[str, Any]:
    payload = {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "module_path": row.module_path,
        "description": row.description,
        "parent_id": row.parent_id,
        "kind": row.kind,
        "owner_team": row.owner_team,
        "sort_order": row.sort_order,
        "path": row.path,
        "is_navigable": row.is_navigable,
        "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if atom_count is not None:
        payload["atom_count"] = atom_count
    if children is not None:
        payload["children"] = children
    return payload


def list_modules(
    session: Session,
    tenant_id: str,
    *,
    kind: str | None = "business_module",
    navigable_only: bool = True,
    include_archived: bool = False,
) -> list[dict[str, Any]]:
    statement = select(AtomFamily).where(AtomFamily.tenant_id == tenant_id)
    if kind:
        statement = statement.where(AtomFamily.kind == kind)
    if navigable_only:
        statement = statement.where(col(AtomFamily.is_navigable).is_(True))
    if not include_archived:
        statement = statement.where(AtomFamily.status == "active")
    rows = list(session.exec(statement.order_by(col(AtomFamily.sort_order), AtomFamily.name)).all())
    counts = dict(
        session.exec(
            select(Atom.module_id, func.count())
            .where(Atom.tenant_id == tenant_id, col(Atom.module_id).is_not(None))
            .group_by(Atom.module_id)
        ).all()
    )
    return [_module_dict(row, atom_count=int(counts.get(row.id, 0))) for row in rows]


def get_module(session: Session, tenant_id: str, module_id: str) -> AtomFamily:
    module = session.get(AtomFamily, module_id)
    if module is None or module.tenant_id != tenant_id:
        raise not_found("atom_family", module_id)
    return module


def module_tree(
    session: Session,
    tenant_id: str,
    *,
    include_archived: bool = False,
) -> list[dict[str, Any]]:
    rows = list_modules(
        session,
        tenant_id,
        kind="business_module",
        navigable_only=False,
        include_archived=include_archived,
    )
    by_id = {row["id"]: {**row, "children": []} for row in rows}
    roots: list[dict[str, Any]] = []
    for row in rows:
        node = by_id[row["id"]]
        parent_id = row["parent_id"]
        if parent_id and parent_id in by_id:
            by_id[parent_id]["children"].append(node)
        else:
            roots.append(node)
    return roots


def create_module(session: Session, tenant_id: str, payload: ModuleCreate) -> AtomFamily:
    existing = session.exec(
        select(AtomFamily).where(
            AtomFamily.tenant_id == tenant_id,
            AtomFamily.code == payload.code,
        )
    ).first()
    if existing is not None:
        raise conflict("MODULE_CODE_EXISTS", f"Module exists: {payload.code}")
    parent = None
    if payload.parent_id:
        parent = get_module(session, tenant_id, payload.parent_id)
        if parent.kind != "business_module":
            raise bad_request("MODULE_PARENT_INVALID", "Parent must be a business module")
    path = payload.path
    if not path and parent is not None:
        path = f"{parent.path or parent.name}/{payload.name}"
    module = AtomFamily(
        tenant_id=tenant_id,
        code=payload.code.strip().upper(),
        name=payload.name,
        module_path=payload.module_path,
        description=payload.description,
        parent_id=payload.parent_id,
        kind=payload.kind,
        owner_team=payload.owner_team,
        sort_order=payload.sort_order,
        path=path or payload.module_path,
        is_navigable=payload.is_navigable,
    )
    session.add(module)
    session.commit()
    session.refresh(module)
    return module


def update_module(
    session: Session,
    tenant_id: str,
    module_id: str,
    payload: ModuleUpdate,
) -> AtomFamily:
    module = get_module(session, tenant_id, module_id)
    changes = payload.model_dump(exclude_unset=True)
    parent_id = changes.get("parent_id")
    if parent_id:
        if parent_id == module.id:
            raise bad_request("MODULE_CYCLE", "A module cannot be its own parent")
        parent = get_module(session, tenant_id, parent_id)
        if parent.kind != "business_module":
            raise bad_request("MODULE_PARENT_INVALID", "Parent must be a business module")
        cursor = parent
        while cursor.parent_id:
            if cursor.parent_id == module.id:
                raise bad_request("MODULE_CYCLE", "Parent would create a cycle")
            cursor = get_module(session, tenant_id, cursor.parent_id)
    for field, value in changes.items():
        if value is not None:
            setattr(module, field, value)
    if changes.get("path") is None and ("name" in changes or "parent_id" in changes):
        if module.parent_id:
            parent = get_module(session, tenant_id, module.parent_id)
            module.path = f"{parent.path or parent.name}/{module.name}"
        else:
            module.path = module.name
    session.add(module)
    session.commit()
    session.refresh(module)
    return module


def archive_module(session: Session, tenant_id: str, module_id: str) -> AtomFamily:
    module = get_module(session, tenant_id, module_id)
    module.status = "archived"
    module.is_navigable = False
    session.add(module)
    session.commit()
    session.refresh(module)
    return module


def bootstrap_module_tree(session: Session, tenant_id: str) -> dict[str, Any]:
    return _bootstrap_module_tree(session, tenant_id)
