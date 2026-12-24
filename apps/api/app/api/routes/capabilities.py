from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.core.actor import AssetDeleteActorDep, AssetEditActorDep, AssetViewActorDep
from app.core.errors import bad_request
from app.schemas.capability import (
    AtomCapabilityBindingCreate,
    AtomCapabilityBindingUpdate,
    BindingReviewRequest,
    CapabilityTemplateCreate,
    CapabilityTemplateUpdate,
)
from app.services import capability_bindings, capability_proposals, capability_templates

router = APIRouter(prefix="/capabilities", tags=["capabilities"])


def _template_dict(template) -> dict[str, Any]:
    return {
        "id": template.id,
        "code": template.code,
        "name": template.name,
        "action_key": template.action_key,
        "category": template.category,
        "description": template.description,
        "owner_team": template.owner_team,
        "status": template.status,
        "version": template.version,
        "current_version_id": template.current_version_id,
        "module_path": template.module_path,
        "object_schema": template.object_schema,
        "role_schema": template.role_schema,
        "terminal_schema": template.terminal_schema,
        "config_schema": template.config_schema,
        "default_config": template.default_config,
        "acceptance_template": template.acceptance_template,
        "estimate_model": template.estimate_model,
        "rule_slots": template.rule_slots,
        "process_slots": template.process_slots,
        "intent_patterns": template.intent_patterns,
        "examples": template.examples,
        "created_at": template.created_at.isoformat() if template.created_at else None,
        "updated_at": template.updated_at.isoformat() if template.updated_at else None,
    }


def _binding_dict(binding) -> dict[str, Any]:
    return {
        "id": binding.id,
        "atom_id": binding.atom_id,
        "template_id": binding.template_id,
        "template_version_id": binding.template_version_id,
        "object_type": binding.object_type,
        "object_label": binding.object_label,
        "slot_values": binding.slot_values,
        "is_primary": binding.is_primary,
        "confidence": binding.confidence,
        "source": binding.source,
        "status": binding.status,
        "review_status": binding.review_status,
        "review_note": binding.review_note,
        "reviewed_by": binding.reviewed_by,
        "reviewed_at": binding.reviewed_at.isoformat() if binding.reviewed_at else None,
        "created_at": binding.created_at.isoformat() if binding.created_at else None,
        "updated_at": binding.updated_at.isoformat() if binding.updated_at else None,
    }


def _parse_config(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise bad_request("INVALID_CONFIG_JSON", "config must be valid JSON") from exc
    if not isinstance(parsed, dict):
        raise bad_request("INVALID_CONFIG_JSON", "config must be a JSON object")
    return parsed


@router.post("/templates")
def create_template(
    payload: CapabilityTemplateCreate, session: SessionDep, actor: AssetEditActorDep
):
    template = capability_templates.create_template(session, actor.tenant_id, payload)
    return _template_dict(template)


@router.get("/templates")
def list_templates(
    session: SessionDep,
    actor: AssetViewActorDep,
    action: str | None = None,
    status: str | None = None,
    module: str | None = None,
):
    return capability_templates.list_templates(
        session, actor.tenant_id, action=action, status=status, module=module
    )


@router.post("/templates/seed-defaults")
def seed_default_templates(session: SessionDep, actor: AssetEditActorDep):
    counts = capability_templates.ensure_default_templates(session, actor.tenant_id)
    return {"created": counts["created"], "existing": counts["existing"]}


@router.get("/templates/{template_id}")
def get_template(template_id: str, session: SessionDep, actor: AssetViewActorDep):
    return _template_dict(capability_templates.get_template(session, actor.tenant_id, template_id))


@router.patch("/templates/{template_id}")
def update_template(
    template_id: str,
    payload: CapabilityTemplateUpdate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    template = capability_templates.update_template(session, actor.tenant_id, template_id, payload)
    return _template_dict(template)


@router.get("/templates/{template_id}/versions")
def list_template_versions(template_id: str, session: SessionDep, actor: AssetViewActorDep):
    rows = capability_templates.list_template_versions(session, actor.tenant_id, template_id)
    return [
        {
            "id": row.id,
            "template_id": row.template_id,
            "semver": row.semver,
            "status": row.status,
            "content_hash": row.content_hash,
            "supersedes_id": row.supersedes_id,
            "published_at": row.published_at.isoformat() if row.published_at else None,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


@router.get("/template-versions/{version_id}")
def get_template_version(version_id: str, session: SessionDep, actor: AssetViewActorDep):
    row = capability_templates.get_template_version(session, actor.tenant_id, version_id)
    return {
        "id": row.id,
        "template_id": row.template_id,
        "semver": row.semver,
        "status": row.status,
        "object_schema": row.object_schema,
        "role_schema": row.role_schema,
        "terminal_schema": row.terminal_schema,
        "config_schema": row.config_schema,
        "default_config": row.default_config,
        "acceptance_template": row.acceptance_template,
        "estimate_model": row.estimate_model,
        "rule_slots": row.rule_slots,
        "process_slots": row.process_slots,
        "intent_patterns": row.intent_patterns,
        "examples": row.examples,
        "content_hash": row.content_hash,
        "supersedes_id": row.supersedes_id,
        "published_at": row.published_at.isoformat() if row.published_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/templates/{template_id}/archive")
def archive_template(template_id: str, session: SessionDep, actor: AssetDeleteActorDep):
    template = capability_templates.archive_template(session, actor.tenant_id, template_id)
    return _template_dict(template)


@router.get("/search")
def search_capabilities(
    session: SessionDep,
    actor: AssetViewActorDep,
    module: str | None = None,
    action: str | None = None,
    object_value: str | None = Query(default=None, alias="object"),
    terminal: str | None = None,
    role: str | None = None,
    config: str | None = None,
    limit: int = Query(default=10, ge=1, le=50),
):
    return capability_proposals.search_capabilities(
        session,
        actor.tenant_id,
        module=module,
        action=action,
        object_value=object_value,
        terminal=terminal,
        role=role,
        config=_parse_config(config),
        limit=limit,
    )


@router.post("/bindings")
def create_binding(
    payload: AtomCapabilityBindingCreate, session: SessionDep, actor: AssetEditActorDep
):
    binding = capability_bindings.create_binding(session, actor.tenant_id, payload)
    return _binding_dict(binding)


@router.get("/bindings")
def list_bindings(
    session: SessionDep,
    actor: AssetViewActorDep,
    template_id: str | None = None,
    atom_id: str | None = None,
    object_type: str | None = None,
    status: str | None = None,
):
    rows = capability_bindings.list_bindings(
        session,
        actor.tenant_id,
        template_id=template_id,
        atom_id=atom_id,
        object_type=object_type,
        status=status,
    )
    return [_binding_dict(row) for row in rows]


@router.patch("/bindings/{binding_id}")
def update_binding(
    binding_id: str,
    payload: AtomCapabilityBindingUpdate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    binding = capability_bindings.update_binding(session, actor.tenant_id, binding_id, payload)
    return _binding_dict(binding)


@router.post("/bindings/{binding_id}/review")
def review_binding(
    binding_id: str,
    payload: BindingReviewRequest,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    binding = capability_bindings.review_binding(
        session,
        actor.tenant_id,
        binding_id,
        decision=payload.decision,
        reviewer_id=actor.user_id,
        note=payload.note,
    )
    return _binding_dict(binding)
