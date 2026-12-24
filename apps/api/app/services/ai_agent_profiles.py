"""各专职智能体的独立模型与思考强度配置元数据、校验与解析。"""

from __future__ import annotations

from typing import Any

from app.services import ai_prompt_specs
from app.services.ai_agent_profile_specs import (
    AGENT_FALLBACK_PARENT,
    AGENT_NAMES,
    AGENT_PROFILES,
    AGENT_TOOLS,
    KNOWN_AGENT_IDS,
)
from app.services.ai_config_validation import THINKING_LEVELS, ConfigError


def _clean_override(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {"provider": "", "model": "", "thinkingLevel": ""}
    return {
        "provider": str(raw.get("provider") or "").strip(),
        "model": str(raw.get("model") or "").strip(),
        "thinkingLevel": str(raw.get("thinkingLevel") or "").strip(),
    }


def _model_exists(clean_providers: list[dict[str, Any]], provider: str, model: str) -> bool:
    for item in clean_providers:
        if provider and item["id"] != provider:
            continue
        if any(m["id"] == model for m in (item.get("models") or [])):
            return True
    return False


def _validate_single_override(
    agent_id: str,
    raw: Any,
    clean_providers: list[dict[str, Any]],
    seen_providers: set[str],
) -> dict[str, str]:
    if agent_id not in KNOWN_AGENT_IDS:
        raise ConfigError(f"未知的智能体标识：{agent_id}")
    entry = _clean_override(raw)
    provider, model, thinking = entry["provider"], entry["model"], entry["thinkingLevel"]
    if bool(provider) != bool(model):
        raise ConfigError(f"智能体 {agent_id} 必须同时选择供应商和模型，或同时留空以跟随默认")
    if provider and provider not in seen_providers:
        raise ConfigError(f"智能体 {agent_id} 所选供应商不在清单里：{provider}")
    if model and not _model_exists(clean_providers, provider, model):
        raise ConfigError(f"智能体 {agent_id} 所选模型 {model} 不在对应供应商的模型清单里")
    if thinking and thinking not in THINKING_LEVELS:
        raise ConfigError(f"智能体 {agent_id} 的思考强度不受支持：{thinking}")
    saved: dict[str, str] = {}
    if provider and model:
        saved["provider"] = provider
        saved["model"] = model
    if thinking:
        saved["thinkingLevel"] = thinking
    return saved


def validate_agent_overrides(
    raw_overrides: Any,
    clean_providers: list[dict[str, Any]],
    seen_providers: set[str],
) -> dict[str, dict[str, str]] | None:
    """校验各智能体独立配置；未传入字段时返回 None（保持现有配置不变）。"""
    if raw_overrides is None:
        return None
    if not isinstance(raw_overrides, dict):
        raise ConfigError("agentOverrides 必须是对象")

    cleaned: dict[str, dict[str, str]] = {}
    for agent_id, raw in raw_overrides.items():
        aid = str(agent_id or "").strip()
        saved = _validate_single_override(aid, raw, clean_providers, seen_providers)
        if saved:
            cleaned[aid] = saved
    return cleaned


def apply_agent_overrides(settings: dict[str, Any], clean: dict[str, Any]) -> None:
    """把已校验的智能体独立覆写写入 settings 字典；未传则保留原值。"""
    if "agentOverrides" not in clean:
        return
    if clean["agentOverrides"]:
        settings["agentOverrides"] = clean["agentOverrides"]
    else:
        settings.pop("agentOverrides", None)


def _validate_tool_overrides(agent_id: str, raw: Any) -> dict[str, bool]:
    if not isinstance(raw, dict):
        raise ConfigError(f"智能体 {agent_id} 的 toolOverrides 必须是对象")
    tool_map = {t["name"]: t for t in AGENT_TOOLS.get(agent_id, ())}
    disabled: dict[str, bool] = {}
    for raw_name, raw_enabled in raw.items():
        name = str(raw_name or "").strip()
        if name not in tool_map:
            raise ConfigError(f"智能体 {agent_id} 不存在工具：{name}")
        enabled = bool(raw_enabled)
        if not enabled:
            if tool_map[name].get("required"):
                raise ConfigError(f"核心必选工具不允许停用：{name}")
            disabled[name] = False
    return disabled


def _validate_mcp_bindings(
    agent_id: str, raw: Any, known_mcp_names: set[str] | None
) -> dict[str, bool]:
    if not isinstance(raw, dict):
        raise ConfigError(f"智能体 {agent_id} 的 mcpBindings 必须是对象")
    cleaned: dict[str, bool] = {}
    for raw_name, raw_bound in raw.items():
        name = str(raw_name or "").strip()
        if not name:
            continue
        if known_mcp_names is not None and name not in known_mcp_names:
            raise ConfigError(f"未知的 MCP 服务：{name}")
        cleaned[name] = bool(raw_bound)
    return cleaned


def _set_agent_scoped_map(
    settings: dict[str, Any], bucket_key: str, agent_id: str, cleaned: dict[str, Any]
) -> None:
    """原地更新 settings[bucket_key][agent_id]，空字典自动清理以保持配置文件整洁。"""
    raw_bucket = settings.get(bucket_key)
    bucket: dict[str, Any] = dict(raw_bucket) if isinstance(raw_bucket, dict) else {}
    if cleaned:
        bucket[agent_id] = cleaned
    else:
        bucket.pop(agent_id, None)
    if bucket:
        settings[bucket_key] = bucket
    else:
        settings.pop(bucket_key, None)


def apply_single_agent_override(
    settings: dict[str, Any],
    agent_id: str,
    raw: Any,
    clean_providers: list[dict[str, Any]],
    seen_providers: set[str],
    known_mcp_names: set[str] | None = None,
) -> None:
    """校验并原地更新单个智能体的模型/思考强度/工具开关/MCP 绑定；各自独立更新互不覆盖。"""
    aid = str(agent_id or "").strip()
    if aid not in KNOWN_AGENT_IDS:
        raise ConfigError(f"未知的智能体标识：{aid}")
    if not isinstance(raw, dict):
        raise ConfigError("配置载荷必须是对象")

    if any(key in raw for key in ("provider", "model", "thinkingLevel")):
        saved = _validate_single_override(aid, raw, clean_providers, seen_providers)
        _set_agent_scoped_map(settings, "agentOverrides", aid, saved)

    if "toolOverrides" in raw:
        disabled = _validate_tool_overrides(aid, raw.get("toolOverrides"))
        _set_agent_scoped_map(settings, "agentToolOverrides", aid, disabled)

    if "mcpBindings" in raw:
        bindings = _validate_mcp_bindings(aid, raw.get("mcpBindings"), known_mcp_names)
        _set_agent_scoped_map(settings, "agentMcpBindings", aid, bindings)


def _effective_override_with_source(
    overrides: dict[str, Any], agent_id: str | None
) -> tuple[dict[str, str], str, str]:
    """按「自身覆盖 > 父级原型智能体覆盖」合并模型与思考强度，并返回来源（self/parent/default）。"""
    chain: list[tuple[str, str]] = []
    if agent_id:
        chain.append((agent_id, "self"))
        parent = AGENT_FALLBACK_PARENT.get(agent_id)
        if parent:
            chain.append((parent, "parent"))
    eff_provider = ""
    eff_model = ""
    eff_thinking = ""
    model_source = "default"
    thinking_source = "default"
    for candidate_id, src in chain:
        ov = _clean_override(overrides.get(candidate_id))
        if not (eff_provider and eff_model) and ov["provider"] and ov["model"]:
            eff_provider = ov["provider"]
            eff_model = ov["model"]
            model_source = src
        if not eff_thinking and ov["thinkingLevel"] in THINKING_LEVELS:
            eff_thinking = ov["thinkingLevel"]
            thinking_source = src
    return (
        {"provider": eff_provider, "model": eff_model, "thinkingLevel": eff_thinking},
        model_source,
        thinking_source,
    )


def _effective_override(overrides: dict[str, Any], agent_id: str | None) -> dict[str, str]:
    eff, _, _ = _effective_override_with_source(overrides, agent_id)
    return eff


def _is_prototype_family(agent_id: str) -> bool:
    return agent_id == "prototype-agent" or agent_id.startswith("prototype-")


def build_agent_configs_view(
    settings: dict[str, Any], mcp_servers: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """构造返回给配置页的全部专职智能体配置视图（含独立覆盖、工具开关、MCP 绑定与继承来源）。"""
    default_provider = str(settings.get("defaultProvider") or "").strip()
    default_model = str(settings.get("defaultModel") or "").strip()
    default_thinking = str(settings.get("defaultThinkingLevel") or "medium").strip() or "medium"
    raw_overrides = settings.get("agentOverrides")
    overrides = raw_overrides if isinstance(raw_overrides, dict) else {}
    raw_tool_overrides = settings.get("agentToolOverrides")
    tool_overrides_all = raw_tool_overrides if isinstance(raw_tool_overrides, dict) else {}
    raw_mcp_bindings = settings.get("agentMcpBindings")
    mcp_bindings_all = raw_mcp_bindings if isinstance(raw_mcp_bindings, dict) else {}
    servers_list = mcp_servers or []

    items: list[dict[str, Any]] = []
    for profile in AGENT_PROFILES:
        aid = profile["id"]
        own = _clean_override(overrides.get(aid))
        has_model_override = bool(own["provider"] and own["model"])
        eff, model_source, thinking_source = _effective_override_with_source(overrides, aid)
        eff_provider = eff["provider"] or default_provider
        eff_model = eff["model"] or default_model
        eff_thinking = eff["thinkingLevel"] or default_thinking
        parent_id = AGENT_FALLBACK_PARENT.get(aid, "")
        prompt_id = str(profile.get("promptId") or "")
        disabled_map = tool_overrides_all.get(aid)
        disabled_dict = disabled_map if isinstance(disabled_map, dict) else {}
        agent_tools = [
            {
                **tool,
                "enabled": True
                if tool.get("required")
                else (disabled_dict.get(tool["name"]) is not False),
            }
            for tool in AGENT_TOOLS.get(aid, ())
        ]
        own_mcp = mcp_bindings_all.get(aid)
        own_mcp_dict = own_mcp if isinstance(own_mcp, dict) else {}
        default_bound = _is_prototype_family(aid)
        resolved_mcp: dict[str, bool] = {}
        for srv in servers_list:
            srv_name = str(srv.get("name") or "")
            if not srv_name:
                continue
            if srv_name in own_mcp_dict:
                resolved_mcp[srv_name] = bool(own_mcp_dict[srv_name])
            else:
                resolved_mcp[srv_name] = default_bound

        items.append(
            {
                "id": aid,
                "name": profile["name"],
                "scope": profile["scope"],
                "pipelineOrder": int(profile.get("pipelineOrder") or 0),
                "pipelineStage": str(profile.get("pipelineStage") or ""),
                "promptId": prompt_id,
                "extraPromptIds": list(profile.get("extraPromptIds") or ()),
                "promptAnchors": list(ai_prompt_specs.PROMPT_ANCHORS.get(prompt_id, ())),
                "tools": agent_tools,
                "mcpBindings": resolved_mcp,
                "parentId": parent_id,
                "parentName": AGENT_NAMES.get(parent_id, "") if parent_id else "",
                "recommendedThinkingLevel": profile["defaultThinkingFallback"],
                "provider": own["provider"] if has_model_override else "",
                "model": own["model"] if has_model_override else "",
                "thinkingLevel": own["thinkingLevel"],
                "effectiveProvider": eff_provider,
                "effectiveModel": eff_model,
                "effectiveThinkingLevel": eff_thinking,
                "modelSource": model_source,
                "thinkingSource": thinking_source,
            }
        )
    return items


def resolve_agent_model_ref(settings: dict[str, Any], agent_id: str | None = None) -> str:
    """按「智能体覆盖 > 父级原型智能体覆盖 > 全局默认」解析 provider/model 字符串。"""
    if agent_id:
        raw_overrides = settings.get("agentOverrides")
        if isinstance(raw_overrides, dict):
            eff = _effective_override(raw_overrides, agent_id)
            if eff["provider"] and eff["model"]:
                return f"{eff['provider']}/{eff['model']}"
    provider = str(settings.get("defaultProvider") or "").strip()
    model = str(settings.get("defaultModel") or "").strip()
    if provider and model:
        return f"{provider}/{model}"
    return model


def resolve_agent_thinking(
    settings: dict[str, Any], agent_id: str | None = None, fallback: str = "medium"
) -> str:
    """按「智能体覆盖 > 父级原型智能体覆盖 > 全局默认 > fallback」解析思考强度。"""
    if agent_id:
        raw_overrides = settings.get("agentOverrides")
        if isinstance(raw_overrides, dict):
            eff = _effective_override(raw_overrides, agent_id)
            if eff["thinkingLevel"] in THINKING_LEVELS:
                return eff["thinkingLevel"]
    default_level = str(settings.get("defaultThinkingLevel") or "").strip()
    if default_level in THINKING_LEVELS:
        return default_level
    return fallback if fallback in THINKING_LEVELS else "medium"
