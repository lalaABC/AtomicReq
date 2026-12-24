from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.api.deps import SessionDep
from app.core.actor import AssetEditActorDep, AssetViewActorDep
from app.schemas.rule import RuleBindingCreate, RuleCreate, RuleUpdate
from app.services import (
    ai_draft_service,
    rule_service,
    rule_service_bindings,
    rule_service_common,
)
from app.services.rule_service_bindings import list_rule_bindings, rules_for_target
from app.services.rule_service_payload import _rule_dict

router = APIRouter(prefix="/rules", tags=["rules"])


class RuleAiDraftRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


@router.post("/ai-draft")
def ai_draft_rule(payload: RuleAiDraftRequest, actor: AssetEditActorDep):
    """一句话起草通用业务规则草案：零副作用、不落库，人工确认后再 POST /rules 创建。"""
    _ = actor
    return ai_draft_service.draft_rule(payload.prompt)


def _binding_dict(binding) -> dict:
    return {
        "id": binding.id,
        "rule_version_id": binding.rule_version_id,
        "target_type": binding.target_type,
        "target_id": binding.target_id,
        "condition": binding.condition,
        "priority": binding.priority,
        "required": binding.required,
    }


@router.get("/applicable")
def applicable_rules(
    session: SessionDep,
    actor: AssetViewActorDep,
    target_type: str,
    target_id: str,
    module_id: str | None = None,
):
    return rules_for_target(
        session,
        actor.tenant_id,
        target_type=target_type,
        target_id=target_id,
        module_id=module_id,
    )


@router.post("")
def create_rule(payload: RuleCreate, session: SessionDep, actor: AssetEditActorDep):
    rule = rule_service.create_rule(session, actor.tenant_id, payload, actor_id=actor.user_id)
    return _rule_dict(session, rule, include_versions=True)


@router.get("")
def list_rules(
    session: SessionDep,
    actor: AssetViewActorDep,
    q: str | None = None,
    rule_type: str | None = None,
    scope: str | None = None,
    status: str | None = None,
    include_archived: bool = False,
):
    return rule_service.list_rules(
        session,
        actor.tenant_id,
        q=q,
        rule_type=rule_type,
        scope=scope,
        status=status,
        include_archived=include_archived,
    )


@router.get("/{rule_id}")
def get_rule(rule_id: str, session: SessionDep, actor: AssetViewActorDep):
    rule = rule_service_common.get_rule(session, actor.tenant_id, rule_id)
    return _rule_dict(session, rule, include_versions=True)


@router.patch("/{rule_id}")
def update_rule(
    rule_id: str,
    payload: RuleUpdate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    rule = rule_service.update_rule(
        session, actor.tenant_id, rule_id, payload, actor_id=actor.user_id
    )
    return _rule_dict(session, rule, include_versions=True)


@router.post("/{rule_id}/bindings")
def add_binding(
    rule_id: str,
    payload: RuleBindingCreate,
    session: SessionDep,
    actor: AssetEditActorDep,
):
    binding = rule_service_bindings.add_binding(session, actor.tenant_id, rule_id, payload)
    return _binding_dict(binding)


@router.get("/{rule_id}/bindings")
def list_bindings(
    rule_id: str,
    session: SessionDep,
    actor: AssetViewActorDep,
    limit: int = Query(default=100, ge=1, le=500),
):
    rule_service_common.get_rule(session, actor.tenant_id, rule_id)
    return [
        _binding_dict(row) for row in list_rule_bindings(session, actor.tenant_id, rule_id)[:limit]
    ]
