from datetime import UTC, datetime

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import AtomVersion, Project, RequirementVariant, VariantOption
from app.services import audit_service
from app.services.atom_version_service import (
    require_atom,
    require_version,
    sync_acceptance,
    version_payload,
)
from app.services.common import bump_semver, canonical_hash, validate_semver
from app.services.variant_delta import merge_delta as merge_delta


def add_option(session: Session, actor: Actor, version_id: str, payload) -> VariantOption:
    version = require_version(session, version_id, actor.tenant_id)
    if version.status not in {"draft", "review"}:
        raise conflict(
            "VERSION_IMMUTABLE",
            "Variant options can only be added to a draft/review version; create a new version",
        )
    existing = session.exec(
        select(VariantOption).where(
            VariantOption.atom_version_id == version_id, VariantOption.key == payload.key
        )
    ).first()
    if existing:
        raise conflict("VARIANT_KEY_EXISTS", f"Variant key already exists: {payload.key}")
    if payload.type in {"single_select", "multi_select"} and not payload.options:
        raise bad_request("VARIANT_OPTIONS_REQUIRED", "Select variants need at least one option")
    if payload.default_value is not None and payload.options:
        defaults = (
            payload.default_value
            if isinstance(payload.default_value, list)
            else [payload.default_value]
        )
        option_values = [
            item.get("value") if isinstance(item, dict) else item for item in payload.options
        ]
        if any(value not in option_values for value in defaults):
            raise bad_request("VARIANT_DEFAULT_INVALID", "Default value must be one of the options")

    option = VariantOption(
        atom_version_id=version_id,
        key=payload.key,
        name=payload.name,
        type=payload.type,
        required=payload.required,
        default_value=payload.default_value,
        options=payload.options,
        rules=payload.rules,
        estimate_delta=payload.estimate_delta,
        acceptance_delta=payload.acceptance_delta,
    )
    session.add(option)
    audit_service.record(
        session,
        actor,
        object_type="variant_option",
        object_id=option.id,
        action="created",
        after={"atom_version_id": version_id, "key": payload.key},
    )
    session.commit()
    session.refresh(option)
    return option


def list_options(session: Session, version_id: str) -> list[VariantOption]:
    return list(
        session.exec(select(VariantOption).where(VariantOption.atom_version_id == version_id)).all()
    )


def update_option(session: Session, actor: Actor, option_id: str, payload) -> VariantOption:
    option = session.get(VariantOption, option_id)
    if option is None:
        raise not_found("variant_option", option_id)
    version = require_version(session, option.atom_version_id, actor.tenant_id)
    if version.status not in {"draft", "review"}:
        raise conflict(
            "VERSION_IMMUTABLE",
            "Variant options can only be edited on a draft/review version",
        )
    before = {
        "name": option.name,
        "type": option.type,
        "required": option.required,
        "default_value": option.default_value,
        "options": option.options,
        "estimate_delta": option.estimate_delta,
    }
    for field in (
        "name",
        "type",
        "required",
        "default_value",
        "options",
        "rules",
        "estimate_delta",
        "acceptance_delta",
    ):
        value = getattr(payload, field)
        if value is not None:
            setattr(option, field, value)
    option_values = [
        item.get("value") if isinstance(item, dict) else item for item in option.options
    ]
    if option.default_value is not None and option_values:
        defaults = (
            option.default_value
            if isinstance(option.default_value, list)
            else [option.default_value]
        )
        if any(value not in option_values for value in defaults):
            raise bad_request("VARIANT_DEFAULT_INVALID", "Default value must be one of the options")
    session.add(option)
    audit_service.record(
        session,
        actor,
        object_type="variant_option",
        object_id=option.id,
        action="updated",
        before=before,
        after={
            "name": option.name,
            "type": option.type,
            "required": option.required,
            "default_value": option.default_value,
            "options": option.options,
            "estimate_delta": option.estimate_delta,
        },
    )
    session.commit()
    session.refresh(option)
    return option


def delete_option(session: Session, actor: Actor, option_id: str) -> None:
    option = session.get(VariantOption, option_id)
    if option is None:
        raise not_found("variant_option", option_id)
    version = require_version(session, option.atom_version_id, actor.tenant_id)
    if version.status not in {"draft", "review"}:
        raise conflict(
            "VERSION_IMMUTABLE",
            "Variant options can only be deleted on a draft/review version",
        )
    session.delete(option)
    audit_service.record(
        session,
        actor,
        object_type="variant_option",
        object_id=option.id,
        action="deleted",
        before={"key": option.key, "name": option.name},
    )
    session.commit()


def create_derived(session: Session, actor: Actor, payload) -> RequirementVariant:
    base = require_version(session, payload.base_atom_version_id, actor.tenant_id)
    if payload.project_id:
        project = session.get(Project, payload.project_id)
        if project is None or project.tenant_id != actor.tenant_id:
            raise not_found("project", payload.project_id)
    if session.exec(
        select(RequirementVariant).where(
            RequirementVariant.tenant_id == actor.tenant_id,
            RequirementVariant.code == payload.code,
        )
    ).first():
        raise conflict("VARIANT_CODE_EXISTS", f"Variant code already exists: {payload.code}")
    # Validate the delta eagerly so bad payloads never enter the store.
    merge_delta(base, payload.delta)

    variant = RequirementVariant(
        tenant_id=actor.tenant_id,
        code=payload.code,
        name=payload.name,
        base_atom_version_id=payload.base_atom_version_id,
        project_id=payload.project_id,
        variant_kind=payload.variant_kind,
        delta=payload.delta,
        status="draft",
        rationale=payload.rationale,
        merge_status="not_merged",
    )
    session.add(variant)
    audit_service.record(
        session,
        actor,
        object_type="requirement_variant",
        object_id=variant.id,
        action="created",
        after={"base_atom_version_id": payload.base_atom_version_id, "code": payload.code},
    )
    session.commit()
    session.refresh(variant)
    return variant


def promote(session: Session, actor: Actor, variant_id: str, payload) -> AtomVersion:
    variant = session.get(RequirementVariant, variant_id)
    if variant is None or variant.tenant_id != actor.tenant_id:
        raise not_found("requirement_variant", variant_id)
    if variant.promoted_to_version_id:
        raise conflict("VARIANT_ALREADY_PROMOTED", "Variant has already been promoted")
    if variant.status == "rejected":
        raise conflict("VARIANT_REJECTED", "A rejected variant cannot be promoted")

    base = require_version(session, variant.base_atom_version_id, actor.tenant_id)
    atom = require_atom(session, base.atom_id, actor.tenant_id)

    semver = payload.semver or bump_semver(base.semver, payload.level)
    try:
        validate_semver(semver)
    except ValueError as exc:
        raise bad_request("INVALID_SEMVER", str(exc)) from exc
    if session.exec(
        select(AtomVersion).where(AtomVersion.atom_id == atom.id, AtomVersion.semver == semver)
    ).first():
        raise conflict("VERSION_EXISTS", f"Version already exists: {semver}")

    merged = merge_delta(base, variant.delta)
    version = AtomVersion(
        tenant_id=actor.tenant_id,
        atom_id=atom.id,
        semver=semver,
        status="draft",
        statement=merged["statement"],
        scope=merged.get("scope") or {},
        content=merged.get("content") or {},
        rules=merged.get("rules") or [],
        exclusions=merged.get("exclusions") or [],
        estimate=merged.get("estimate") or {},
        acceptance=merged.get("acceptance") or [],
        content_hash="",
        supersedes_id=base.id,
        created_by=actor.id,
    )
    version.content_hash = canonical_hash(version_payload(version))
    session.add(version)
    session.flush()

    atom.current_version_id = version.id
    atom.updated_at = datetime.now(UTC)
    session.add(atom)
    sync_acceptance(session, version, merged.get("acceptance") or [])

    variant.status = "promoted"
    variant.merge_status = "promoted"
    variant.promoted_to_version_id = version.id
    variant.updated_at = datetime.now(UTC)
    session.add(variant)

    from app.services.search_service_reindex import reindex_atom

    reindex_atom(session, atom.id)
    audit_service.record(
        session,
        actor,
        object_type="atom_version",
        object_id=version.id,
        action="promoted_from_variant",
        after={
            "variant_id": variant.id,
            "base_atom_version_id": base.id,
            "semver": semver,
            "hash": version.content_hash,
        },
    )
    session.commit()
    session.refresh(version)
    return version


def list_variants(
    session: Session, *, tenant_id: str, atom_id: str | None = None
) -> list[RequirementVariant]:
    statement = select(RequirementVariant).where(RequirementVariant.tenant_id == tenant_id)
    if atom_id:
        version_ids = [
            row.id
            for row in session.exec(select(AtomVersion).where(AtomVersion.atom_id == atom_id)).all()
        ]
        if not version_ids:
            return []
        statement = statement.where(col(RequirementVariant.base_atom_version_id).in_(version_ids))
    return list(session.exec(statement.order_by(col(RequirementVariant.created_at).desc())).all())
