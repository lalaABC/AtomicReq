from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session

from app.core.actor import Actor
from app.schemas.asset_hierarchy import EditFeatureCowRequest
from app.services import asset_hierarchy_cow
from app.services.asset_hierarchy_service_common import (
    _require_module_variant,
    _require_module_variant_item,
)
from app.services.asset_hierarchy_service_variants import get_module_variant
from app.services.atom_version_service import require_atom, require_version


def edit_feature_cow(
    session: Session,
    actor: Actor,
    variant_id: str,
    item_id: str,
    payload: EditFeatureCowRequest,
) -> dict[str, Any]:
    """In-place standard feature edit inside a module variant with 3 COW strategies."""
    variant = _require_module_variant(session, variant_id, actor.tenant_id)
    item = _require_module_variant_item(session, variant_id, item_id, actor.tenant_id)
    source_atom = require_atom(session, item.atom_id, actor.tenant_id)
    source_version = require_version(session, item.atom_version_id, actor.tenant_id)
    now = datetime.now(UTC)

    # Strategy C: local_override — never touches Atom / AtomVersion
    if payload.strategy == "local_override":
        result = asset_hierarchy_cow.edit_local_override(
            session,
            actor,
            variant=variant,
            item=item,
            source_atom=source_atom,
            source_version=source_version,
            payload=payload,
            now=now,
        )
    else:
        merged = asset_hierarchy_cow._cow_merged_fields(payload, source_version)
        # Strategy A: fork_variant (default) — derive new Atom, replace ONLY this row
        if payload.strategy == "fork_variant":
            result = asset_hierarchy_cow.edit_fork_variant(
                session,
                actor,
                variant=variant,
                item=item,
                source_atom=source_atom,
                source_version=source_version,
                payload=payload,
                now=now,
                merged=merged,
            )
        else:
            # Strategy B: update_master — new minor version on source_atom,
            # sync ALL ModuleVariantItems referencing it.
            result = asset_hierarchy_cow.edit_update_master(
                session,
                actor,
                variant=variant,
                item=item,
                source_atom=source_atom,
                source_version=source_version,
                payload=payload,
                now=now,
                merged=merged,
            )
    result["variant"] = get_module_variant(session, actor.tenant_id, variant.id)
    return result
