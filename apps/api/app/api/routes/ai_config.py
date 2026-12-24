"""全局 AI 配置：模型服务/默认模型/凭据/MCP。

所有 pi agent 会话共用这份配置，且只有 admin 能改：MCP 配置可以声明
任意 command，等价于在服务账号下执行命令，不能开放给普通用户。
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.api.routes.ai_route_helpers import (
    _prompt_state,
    _require_admin,
    _require_ai_hub,
    _require_known_prompt,
    _unwrap,
)
from app.core.actor import ActorDep
from app.core.errors import bad_request
from app.services import (
    ai_config_mcp,
    ai_config_service,
    ai_connectivity_service,
    ai_decision_config,
    ai_prompt_history,
    ai_prompt_store,
    ai_skill_history,
    ai_skills,
    audit_service,
    guard_rules,
)
from app.services.ai_config_mcp import load_mcp

router = APIRouter(prefix="/ai", tags=["ai"])

ConfigError = ai_skills.ConfigError


@router.get("/config")
def get_config(actor: ActorDep) -> dict:
    try:
        return ai_config_service.load_config()
    except ai_config_service.ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.post("/config")
def save_config(payload: dict, actor: ActorDep) -> dict:
    _require_admin(actor)
    try:
        return _unwrap(ai_config_service.save_config(payload))
    except ai_config_service.ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.put("/agents/{agent_id}")
def save_agent_override(agent_id: str, payload: dict, actor: ActorDep) -> dict:
    """单独更新某一个专职智能体的模型与思考强度设置。"""
    _require_admin(actor)
    try:
        return _unwrap(ai_config_service.save_single_agent_override(agent_id, payload))
    except ai_config_service.ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.delete("/config/api-key/{provider_id}")
def clear_api_key(provider_id: str, actor: ActorDep) -> dict:
    _require_admin(actor)
    try:
        return _unwrap(ai_config_service.clear_api_key(provider_id))
    except ai_config_service.ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.delete("/config/decision-api-key")
def clear_decision_api_key(actor: ActorDep) -> dict:
    _require_admin(actor)
    try:
        return _unwrap(ai_decision_config.clear_decision_key())
    except ai_config_service.ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.get("/mcp")
def get_mcp(actor: ActorDep) -> dict:
    _require_admin(actor)
    try:
        return load_mcp()
    except ai_config_service.ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.post("/mcp")
def save_mcp(payload: dict, actor: ActorDep) -> dict:
    _require_admin(actor)
    try:
        return _unwrap(ai_config_mcp.save_mcp(payload))
    except ai_config_service.ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.post("/models")
async def list_remote_models(body: dict, actor: ActorDep) -> dict:
    _require_admin(actor)
    base_url = str(body.get("baseUrl") or "").strip()
    inline_key = str(body.get("apiKey") or "").strip()

    def call() -> dict:
        provider_id = str(body.get("providerId") or "")
        saved_key = (
            ai_config_service._resolve_key(provider_id, "")
            if ai_config_service.provider_matches(provider_id, base_url)
            else ""
        )
        return ai_config_service.fetch_models(base_url, inline_key or saved_key)

    try:
        return _unwrap(await asyncio.to_thread(call))
    except ai_config_service.ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.post("/test")
async def test_ai_connection(body: dict, actor: ActorDep) -> dict:
    """发起一次真实的 Pi 运行时最小模型探测，验证连通性、首包耗时与思考行为。"""
    _require_admin(actor)
    provider_id = str(body.get("providerId") or "").strip()
    model_id = str(body.get("modelId") or "").strip()
    thinking_level = str(body.get("thinkingLevel") or "").strip()
    return await asyncio.to_thread(
        ai_connectivity_service.test_model_connection,
        provider_id=provider_id,
        model_id=model_id,
        thinking_level=thinking_level,
    )


@router.post("/decision/test")
async def test_decision_connection(body: dict, actor: ActorDep) -> dict:
    """发起一次决策模型最小探测，验证接口协议、地址、密钥与响应耗时。"""
    _require_admin(actor)
    return await asyncio.to_thread(ai_decision_config.run_decision_test, body or None)


@router.get("/prompts")
def list_prompts(actor: ActorDep) -> dict:
    _require_ai_hub(actor)
    try:
        return {"items": ai_prompt_store.list_prompts()}
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.put("/prompts/{prompt_id}/draft")
def save_prompt_draft(prompt_id: str, body: dict, session: SessionDep, actor: ActorDep) -> dict:
    """只存草稿，智能体继续用已发布版本。"""
    _require_admin(actor)
    try:
        before = _prompt_state(ai_prompt_store.get_prompt(prompt_id))
        item = ai_prompt_store.save_draft(prompt_id, str(body.get("content") or ""))
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc
    audit_service.record_and_commit(
        session, actor, "ai_prompt", prompt_id, "draft", before, _prompt_state(item)
    )
    return item


@router.delete("/prompts/{prompt_id}/draft")
def discard_prompt_draft(prompt_id: str, session: SessionDep, actor: ActorDep) -> dict:
    _require_admin(actor)
    try:
        before = _prompt_state(ai_prompt_store.get_prompt(prompt_id))
        item = ai_prompt_store.discard_draft(prompt_id)
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc
    audit_service.record_and_commit(
        session, actor, "ai_prompt", prompt_id, "draft_discard", before, _prompt_state(item)
    )
    return item


@router.post("/prompts/{prompt_id}/publish")
def publish_prompt(prompt_id: str, body: dict, session: SessionDep, actor: ActorDep) -> dict:
    """发布成新版本；下一轮智能体运行按新内容执行。"""
    _require_admin(actor)
    try:
        before = _prompt_state(ai_prompt_store.get_prompt(prompt_id))
        item = ai_prompt_store.publish(prompt_id, str(body.get("content") or ""))
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc
    audit_service.record_and_commit(
        session, actor, "ai_prompt", prompt_id, "publish", before, _prompt_state(item)
    )
    return item


@router.get("/prompts/{prompt_id}/history")
def list_prompt_history(prompt_id: str, actor: ActorDep) -> dict:
    _require_ai_hub(actor)
    _require_known_prompt(prompt_id)
    try:
        return {"items": ai_prompt_history.list_versions(prompt_id)}
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.get("/prompts/{prompt_id}/history/{version_id}")
def read_prompt_history(prompt_id: str, version_id: str, actor: ActorDep) -> dict:
    _require_ai_hub(actor)
    _require_known_prompt(prompt_id)
    try:
        return ai_prompt_history.read_version(prompt_id, version_id)
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.get("/prompts/{prompt_id}/diff/{version_id}")
def diff_prompt_history(prompt_id: str, version_id: str, actor: ActorDep) -> dict:
    """某个历史版本与当前已发布正文的逐行差异。"""
    _require_ai_hub(actor)
    _require_known_prompt(prompt_id)
    try:
        return ai_prompt_store.diff_with_published(prompt_id, version_id)
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.post("/prompts/{prompt_id}/restore/{version_id}")
def restore_prompt(prompt_id: str, version_id: str, session: SessionDep, actor: ActorDep) -> dict:
    """把历史版本重新发布成新版本；原版本原样保留，可以再恢复回来。"""
    _require_admin(actor)
    _require_known_prompt(prompt_id)
    try:
        before = _prompt_state(ai_prompt_store.get_prompt(prompt_id))
        item = ai_prompt_store.restore(prompt_id, version_id)
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc
    audit_service.record_and_commit(
        session, actor, "ai_prompt", prompt_id, "restore", before, _prompt_state(item), version_id
    )
    return item


@router.get("/skills")
def list_skills(actor: ActorDep) -> dict:
    _require_ai_hub(actor)
    try:
        return {
            "items": ai_skills.list_skills(),
            "agents": ai_skills.agent_options(),
        }
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.put("/skills/{skill_id}")
def save_skill(skill_id: str, body: dict, session: SessionDep, actor: ActorDep) -> dict:
    _require_admin(actor)
    agent_id = body.get("agentId")
    try:
        before = ai_skills.skill_summary(skill_id, agent_id)
        item = ai_skills.save_skill(
            skill_id,
            agent_id=agent_id,
            filename=body.get("filename"),
            content=body.get("content"),
            enabled=body.get("enabled"),
        )
        after = ai_skills.skill_summary(skill_id, item["agentId"])
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc
    audit_service.record_and_commit(
        session, actor, "ai_skill", f"{item['agentId']}/{skill_id}", "save", before, after
    )
    return item


@router.delete("/skills/{skill_id}")
def delete_skill(
    skill_id: str,
    session: SessionDep,
    actor: ActorDep,
    agent_id: str | None = Query(default=None, alias="agentId"),
) -> dict:
    _require_admin(actor)
    try:
        before = ai_skills.skill_summary(skill_id, agent_id)
        result = ai_skills.delete_skill(skill_id, agent_id)
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc
    audit_service.record_and_commit(
        session, actor, "ai_skill", f"{agent_id or '*'}/{skill_id}", "delete", before, None
    )
    return result


@router.get("/skills/{skill_id}/history")
def list_skill_history(
    skill_id: str, actor: ActorDep, agent_id: str = Query(alias="agentId")
) -> dict:
    _require_ai_hub(actor)
    try:
        return {"items": ai_skill_history.list_skill_versions(skill_id, agent_id)}
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.get("/skills/{skill_id}/history/{version_id}")
def read_skill_history(
    skill_id: str, version_id: str, actor: ActorDep, agent_id: str = Query(alias="agentId")
) -> dict:
    _require_ai_hub(actor)
    try:
        return ai_skill_history.read_skill_version(skill_id, agent_id, version_id)
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc


@router.post("/skills/{skill_id}/restore/{version_id}")
def restore_skill(
    skill_id: str,
    version_id: str,
    session: SessionDep,
    actor: ActorDep,
    agent_id: str = Query(alias="agentId"),
) -> dict:
    """恢复到某个历史版本；当前内容会先被存成快照，所以恢复本身也能撤销。"""
    _require_admin(actor)
    try:
        before = ai_skills.skill_summary(skill_id, agent_id)
        item = ai_skill_history.restore_skill_version(skill_id, agent_id, version_id)
        after = ai_skills.skill_summary(skill_id, item["agentId"])
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc
    audit_service.record_and_commit(
        session,
        actor,
        "ai_skill",
        f"{item['agentId']}/{skill_id}",
        "restore",
        before,
        after,
        version_id,
    )
    return item


@router.get("/guard-rules")
def get_guard_rules(actor: ActorDep) -> dict:
    _require_ai_hub(actor)
    return {"items": guard_rules.describe()}


@router.put("/guard-rules")
def save_guard_rules(body: dict, session: SessionDep, actor: ActorDep) -> dict:
    _require_admin(actor)
    values = body.get("values")
    if not isinstance(values, dict):
        raise bad_request("AGENT_CONFIG_ERROR", "提交内容必须是配置项键值对")
    before = guard_rules.load()
    try:
        items = guard_rules.update(values)
    except ConfigError as exc:
        raise bad_request("AGENT_CONFIG_ERROR", str(exc)) from exc
    after = {item["key"]: item["value"] for item in items}
    audit_service.record_and_commit(
        session, actor, "ai_guard_rules", "guard-rules", "save", before, after
    )
    return {"items": items}
