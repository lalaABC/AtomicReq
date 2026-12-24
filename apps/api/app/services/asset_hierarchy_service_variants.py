from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict
from app.models import (
    AtomVersion,
    IndustrySolution,
    ModuleVariant,
    ModuleVariantItem,
    SolutionModuleBinding,
)
from app.schemas.asset_hierarchy import (
    ModuleVariantCreate,
    ModuleVariantItemCreate,
    ModuleVariantUpdate,
)
from app.services import audit_service
from app.services.asset_hierarchy_service_common import (
    AssetInUseError,
    _require_module_variant,
    _require_module_variant_item,
    _validate_module_family,
)
from app.services.asset_hierarchy_service_payload import _build_variant_items_payload, _group_items
from app.services.atom_version_service import (
    latest_published_version,
    require_atom,
    require_version,
)
from app.services.common import normalize_estimate, round_hours


def list_module_variants(
    session: Session,
    tenant_id: str,
    *,
    module_id: str | None = None,
    status_filter: str | None = None,
) -> list[dict[str, Any]]:
    stmt = select(ModuleVariant).where(ModuleVariant.tenant_id == tenant_id)
    if module_id is not None:
        stmt = stmt.where(ModuleVariant.module_id == module_id)
    if status_filter is not None:
        stmt = stmt.where(ModuleVariant.status == status_filter)
    variants = session.exec(
        stmt.order_by(col(ModuleVariant.updated_at).desc(), col(ModuleVariant.code))
    ).all()

    results: list[dict[str, Any]] = []
    for variant in variants:
        items, role_hours, total_hours, _, _ = _build_variant_items_payload(
            session, tenant_id, variant.id
        )
        results.append(
            {
                "id": variant.id,
                "module_id": variant.module_id,
                "code": variant.code,
                "name": variant.name,
                "diff_note": variant.diff_note,
                "tech_stack": variant.tech_stack,
                "status": variant.status,
                "item_count": len(items),
                "role_hours": role_hours,
                "total_hours": total_hours,
                "total_days": round_hours(total_hours / 8),
                "created_at": variant.created_at,
                "updated_at": variant.updated_at,
            }
        )
    return results


def create_module_variant(
    session: Session, actor: Actor, payload: ModuleVariantCreate
) -> dict[str, Any]:
    code = payload.code.strip().upper()
    if session.exec(
        select(ModuleVariant).where(
            ModuleVariant.tenant_id == actor.tenant_id, ModuleVariant.code == code
        )
    ).first():
        raise conflict("MODULE_VARIANT_CODE_EXISTS", f"Module variant code already exists: {code}")
    _validate_module_family(session, actor.tenant_id, payload.module_id)

    variant = ModuleVariant(
        tenant_id=actor.tenant_id,
        module_id=payload.module_id,
        code=code,
        name=payload.name.strip(),
        diff_note=payload.diff_note,
        tech_stack=payload.tech_stack,
        status=payload.status,
    )
    session.add(variant)
    session.flush()
    audit_service.record(
        session,
        actor,
        object_type="module_variant",
        object_id=variant.id,
        action="created",
        after={"code": variant.code, "name": variant.name, "module_id": variant.module_id},
    )
    session.commit()
    return get_module_variant(session, actor.tenant_id, variant.id)


def get_module_variant(session: Session, tenant_id: str, variant_id: str) -> dict[str, Any]:
    variant = _require_module_variant(session, variant_id, tenant_id)
    items, role_hours, total_hours, _, _ = _build_variant_items_payload(
        session, tenant_id, variant.id
    )
    return {
        "id": variant.id,
        "module_id": variant.module_id,
        "code": variant.code,
        "name": variant.name,
        "diff_note": variant.diff_note,
        "tech_stack": variant.tech_stack,
        "status": variant.status,
        "item_count": len(items),
        "role_hours": role_hours,
        "total_hours": total_hours,
        "total_days": round_hours(total_hours / 8),
        "items": items,
        "groups": _group_items(items),
        "created_at": variant.created_at,
        "updated_at": variant.updated_at,
    }


def update_module_variant(
    session: Session, actor: Actor, variant_id: str, payload: ModuleVariantUpdate
) -> dict[str, Any]:
    variant = _require_module_variant(session, variant_id, actor.tenant_id)
    before = {
        "module_id": variant.module_id,
        "name": variant.name,
        "diff_note": variant.diff_note,
        "tech_stack": variant.tech_stack,
        "status": variant.status,
    }
    if payload.module_id is not None:
        _validate_module_family(session, actor.tenant_id, payload.module_id)
        variant.module_id = payload.module_id
    if payload.name is not None:
        variant.name = payload.name.strip()
    if payload.diff_note is not None:
        variant.diff_note = payload.diff_note
    if payload.tech_stack is not None:
        variant.tech_stack = payload.tech_stack
    if payload.status is not None:
        variant.status = payload.status
    variant.updated_at = datetime.now(UTC)
    session.add(variant)
    audit_service.record(
        session,
        actor,
        object_type="module_variant",
        object_id=variant.id,
        action="updated",
        before=before,
        after={
            "module_id": variant.module_id,
            "name": variant.name,
            "diff_note": variant.diff_note,
            "tech_stack": variant.tech_stack,
            "status": variant.status,
        },
    )
    session.commit()
    return get_module_variant(session, actor.tenant_id, variant.id)


def delete_module_variant(session: Session, actor: Actor, variant_id: str) -> dict[str, Any]:
    variant = _require_module_variant(session, variant_id, actor.tenant_id)
    bindings = list(
        session.exec(
            select(SolutionModuleBinding).where(
                SolutionModuleBinding.tenant_id == actor.tenant_id,
                SolutionModuleBinding.module_variant_id == variant.id,
            )
        ).all()
    )
    if bindings:
        solution_ids = [b.solution_id for b in bindings]
        solutions = list(
            session.exec(
                select(IndustrySolution).where(
                    IndustrySolution.tenant_id == actor.tenant_id,
                    col(IndustrySolution.id).in_(solution_ids),
                )
            ).all()
        )
        references = [
            {
                "solution_id": sol.id,
                "code": sol.code,
                "name": sol.name,
                "industry_name": sol.industry_name,
                "status": sol.status,
            }
            for sol in solutions
        ]
        raise AssetInUseError(
            code="MODULE_VARIANT_IN_USE",
            message=(
                f"模块变体 {variant.code} 正被 {len(references)} 个行业方案引用，请先解绑后再删除"
            ),
            references=references,
        )

    items = list(
        session.exec(
            select(ModuleVariantItem).where(
                ModuleVariantItem.tenant_id == actor.tenant_id,
                ModuleVariantItem.module_variant_id == variant.id,
            )
        ).all()
    )
    for item in items:
        session.delete(item)
    session.flush()
    session.delete(variant)
    audit_service.record(
        session,
        actor,
        object_type="module_variant",
        object_id=variant.id,
        action="deleted",
        before={"code": variant.code, "name": variant.name},
    )
    session.commit()
    return {"id": variant_id, "status": "deleted"}


def add_module_variant_item(
    session: Session, actor: Actor, variant_id: str, payload: ModuleVariantItemCreate
) -> dict[str, Any]:
    variant = _require_module_variant(session, variant_id, actor.tenant_id)
    atom = require_atom(session, payload.atom_id, actor.tenant_id)

    if payload.atom_version_id is not None:
        version = require_version(session, payload.atom_version_id, actor.tenant_id)
        if version.atom_id != atom.id:
            raise bad_request(
                "ATOM_VERSION_MISMATCH",
                f"Version {version.id} does not belong to atom {atom.id}",
            )
    else:
        version = latest_published_version(session, atom.id)
        if version is None and atom.current_version_id:
            version = session.get(AtomVersion, atom.current_version_id)
        if version is None:
            raise bad_request("ATOM_VERSION_REQUIRED", f"Atom {atom.code} has no version")

    existing = session.exec(
        select(ModuleVariantItem).where(
            ModuleVariantItem.module_variant_id == variant.id,
            ModuleVariantItem.atom_id == atom.id,
        )
    ).first()
    if existing is not None:
        raise conflict(
            "MODULE_VARIANT_ITEM_EXISTS",
            f"Atom {atom.code} already exists in module variant {variant.code}",
        )

    override = (
        normalize_estimate(payload.local_estimate_override)
        if payload.local_estimate_override is not None
        else None
    )
    item = ModuleVariantItem(
        tenant_id=actor.tenant_id,
        module_variant_id=variant.id,
        atom_id=atom.id,
        atom_version_id=version.id,
        feature_group=payload.feature_group.strip(),
        requirement_mode=payload.requirement_mode,
        sort_order=payload.sort_order,
        local_estimate_override=override,
    )
    session.add(item)
    variant.updated_at = datetime.now(UTC)
    session.add(variant)
    session.flush()
    audit_service.record(
        session,
        actor,
        object_type="module_variant_item",
        object_id=item.id,
        action="created",
        after={
            "module_variant_id": variant.id,
            "atom_id": atom.id,
            "atom_version_id": version.id,
            "feature_group": item.feature_group,
            "requirement_mode": item.requirement_mode,
        },
    )
    session.commit()
    detail = get_module_variant(session, actor.tenant_id, variant.id)
    return {"item_id": item.id, "variant": detail}


def remove_module_variant_item(
    session: Session, actor: Actor, variant_id: str, item_id: str
) -> dict[str, Any]:
    variant = _require_module_variant(session, variant_id, actor.tenant_id)
    item = _require_module_variant_item(session, variant_id, item_id, actor.tenant_id)
    session.delete(item)
    variant.updated_at = datetime.now(UTC)
    session.add(variant)
    audit_service.record(
        session,
        actor,
        object_type="module_variant_item",
        object_id=item_id,
        action="deleted",
        before={"module_variant_id": variant.id, "atom_id": item.atom_id},
    )
    session.commit()
    return {
        "id": item_id,
        "status": "deleted",
        "variant": get_module_variant(session, actor.tenant_id, variant.id),
    }
