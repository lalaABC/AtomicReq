"""决策模型（Decision Model）独立配置、校验、脱敏视图与密钥清理。

决策模型只输出结构化判定/分类/评分概率，不走 Pi 对话运行时，也不写入 models.json
的对话供应商结构，避免影响原有智能体模型加载。
"""

from __future__ import annotations

import os
from typing import Any

from app.services.ai_config_validation import ConfigError, _check_model_id, provider_key_var

DECISION_KEY_VAR = "AI_DECISION_MODEL_API_KEY"


def masked_key_status(configured: bool) -> dict[str, Any]:
    return {
        "configured": configured,
        "hint": "已保存（不回显）" if configured else "未配置",
    }


def clean_decision_raw(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {
            "enabled": False,
            "providerId": "",
            "baseUrl": "",
            "model": "",
            "apiKey": "",
        }
    return {
        "enabled": bool(raw.get("enabled")),
        "providerId": str(raw.get("providerId") or "").strip(),
        "baseUrl": str(raw.get("baseUrl") or "").strip().rstrip("/"),
        "model": str(raw.get("model") or "").strip(),
        "apiKey": str(raw.get("apiKey") or "").strip(),
    }


def validate_decision_model(raw: Any, seen_providers: set[str]) -> dict[str, Any] | None:
    """校验决策模型配置；未传入该字段时返回 None（保留现有配置不变）。"""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ConfigError("decisionModel 必须是对象")

    entry = clean_decision_raw(raw)
    provider_id = entry["providerId"]
    if provider_id and provider_id not in seen_providers:
        raise ConfigError(f"决策模型所选供应商不在清单里：{provider_id}")

    base_url = entry["baseUrl"]
    if base_url and not base_url.startswith(("http://", "https://")):
        raise ConfigError("决策模型 Base URL 必须以 http:// 或 https:// 开头")

    model = entry["model"]
    if model:
        _check_model_id(model, "决策模型 ID")

    if entry["enabled"]:
        if not provider_id and not base_url:
            raise ConfigError("启用决策模型时，请选择关联供应商或填写 Base URL")
        if "googleapis.com" in base_url.lower() and not model:
            raise ConfigError("启用谷歌官方决策模型时，请填写模型 ID（如 gemini-decision-2）")

    return entry


def apply_decision_model(
    settings: dict[str, Any], clean: dict[str, Any], env_values: dict[str, str]
) -> None:
    """把已校验的决策模型配置写入 settings 字典；密钥另写进 env_values。"""
    entry = clean.get("decisionModel")
    if not isinstance(entry, dict):
        return
    settings["decisionModel"] = {
        "enabled": bool(entry.get("enabled")),
        "providerId": entry["providerId"],
        "baseUrl": entry["baseUrl"],
        "model": entry["model"],
    }
    api_key = str(entry.get("apiKey") or "").strip()
    if api_key:
        env_values[DECISION_KEY_VAR] = api_key


def _provider_key_configured(
    providers: dict[str, Any], provider_id: str, env: dict[str, str]
) -> bool:
    raw = providers.get(provider_id)
    if not isinstance(raw, dict):
        return False
    expr = str(raw.get("apiKey") or "")
    var = expr[1:] if expr.startswith("$") else provider_key_var(provider_id)
    if var and (env.get(var) or os.environ.get(var)):
        return True
    return bool(expr and not expr.startswith("$"))


def build_decision_model_view(
    settings: dict[str, Any], providers: dict[str, Any], env: dict[str, str]
) -> dict[str, Any]:
    """构造返回给前端配置页的决策模型视图（密钥只返回状态，不回传明文）。"""
    entry = clean_decision_raw(settings.get("decisionModel"))
    provider_id = entry["providerId"]
    provider_obj = providers.get(provider_id) if provider_id else None
    effective_base_url = (
        str(provider_obj.get("baseUrl") or "").strip().rstrip("/")
        if isinstance(provider_obj, dict)
        else entry["baseUrl"]
    )
    standalone_ready = bool(env.get(DECISION_KEY_VAR) or os.environ.get(DECISION_KEY_VAR))
    effective_key_ready = (
        _provider_key_configured(providers, provider_id, env) if provider_id else standalone_ready
    )
    return {
        "enabled": entry["enabled"],
        "providerId": provider_id,
        "baseUrl": entry["baseUrl"],
        "model": entry["model"],
        "apiKeyVar": DECISION_KEY_VAR,
        "apiKey": masked_key_status(standalone_ready),
        "effectiveBaseUrl": effective_base_url,
        "effectiveApiKeyConfigured": effective_key_ready,
    }


def clear_decision_key() -> dict[str, Any]:
    from app.services import ai_config_service

    ai_config_service._write_env(ai_config_service.ENV_PATH, {DECISION_KEY_VAR: ""})
    return {"ok": True, "data": ai_config_service.load_config()}


def run_decision_test(override: dict[str, Any] | None = None) -> dict[str, Any]:
    from app.services import ai_decision_probe

    return ai_decision_probe.run_decision_test(override)
