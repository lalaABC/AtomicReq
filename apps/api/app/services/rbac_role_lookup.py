"""按 id / code 解析 RBAC 角色：set_user_roles 的角色来源解析。"""

from __future__ import annotations

from sqlmodel import Session, col, select

from app.core.errors import not_found
from app.models import RbacRole


def _resolve_roles_by_ids(session: Session, tenant_id: str, ids: list[str]) -> dict[str, RbacRole]:
    rows = list(
        session.exec(
            select(RbacRole).where(
                RbacRole.tenant_id == tenant_id,
                col(RbacRole.id).in_(ids),
            )
        ).all()
    )
    found_ids = {r.id for r in rows}
    missing = [rid for rid in ids if rid not in found_ids]
    if missing:
        raise not_found("rbac_role", missing[0])
    return {r.id: r for r in rows}


def _resolve_roles_by_codes(
    session: Session, tenant_id: str, codes: list[str]
) -> dict[str, RbacRole]:
    rows = list(
        session.exec(
            select(RbacRole).where(
                RbacRole.tenant_id == tenant_id,
                col(RbacRole.code).in_(codes),
            )
        ).all()
    )
    found_codes = {r.code for r in rows}
    missing = [code for code in codes if code not in found_codes]
    if missing:
        raise not_found("rbac_role", missing[0])
    return {r.id: r for r in rows}
