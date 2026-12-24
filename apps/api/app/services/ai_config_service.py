"""全局 AI 配置：所有 pi agent 会话共用一份。

配置目录由 `AI_CONFIG_DIR` 指定（默认仓库根 `data/ai`），包含：
- models.json   provider 与模型清单
- settings.json 默认模型与思考级别
- mcp.json      MCP 服务器
- .env          AI_API_KEY_<PROVIDER> 凭据（每个 provider 一个）

原型生成与后续原子侧 Agent 都通过本服务读取/写入，不再各自维护配置。
设计取舍：密钥只写不读。读取接口返回是否已配置，从不回传明文，
避免配置页把 key 泄漏到浏览器历史或截图里。
"""

from __future__ import annotations

import os
import shutil
import sys
from typing import Any

from app.prototype import paths
from app.services import (
    ai_agent_profiles,
    ai_config_mcp,
    ai_config_validation,
    ai_decision_config,
)
from app.services.ai_config_store import _read_env, _read_json, _write_env, _write_json
from app.services.ai_config_validation import (
    MCP_NAMES,
    SUPPORTED_APIS,
    THINKING_LEVELS,
    ConfigError,
    _http_get_json,
    _norm_url,
    provider_key_var,
    validate,
)
from app.services.ai_config_validation import fetch_models as _fetch_models


def fetch_models(base_url: str, api_key: str = "", timeout: float = 12.0) -> dict[str, Any]:
    ai_config_validation._http_get_json = _http_get_json
    return _fetch_models(base_url, api_key, timeout)


__all__ = [
    "ConfigError",
    "MCP_NAMES",
    "SUPPORTED_APIS",
    "THINKING_LEVELS",
    "fetch_models",
    "provider_key_var",
    "validate",
    "_http_get_json",
]

AI_CONFIG_DIR = paths.AI_CONFIG_DIR
PI_AGENT_DIR = paths.PI_AGENT_DIR
MODELS_PATH = PI_AGENT_DIR / "models.json"
SETTINGS_PATH = PI_AGENT_DIR / "settings.json"
ENV_PATH = paths.ENV_PATH
EXAMPLES_DIR = paths.AGENT_CODE_DIR / ".pi" / "agent"


def ensure_seeded() -> None:
    """首次运行时从源码 examples 播种 models/settings/mcp。"""
    AI_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("models", "settings", "mcp"):
        target = AI_CONFIG_DIR / f"{name}.json"
        example = EXAMPLES_DIR / f"{name}.example.json"
        if not target.exists() and example.exists():
            shutil.copyfile(example, target)


def agent_env() -> dict[str, str]:
    """Node agent 子进程的最小环境：不继承数据库/服务端密钥。

    全局 AI 配置通过 AI_CONFIG_DIR 传入；每个 provider 的部署级密钥
    `AI_API_KEY_<PROVIDER>` 原样透传，管理界面保存的密钥则由 Node 自己从
    AI_CONFIG_DIR/.env 读取。审核 CLI 自带的 CLOSURE_REVIEW_TIMEOUT_MS 同样透传。
    """
    allow = ["PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "SHELL", "CLOSURE_REVIEW_TIMEOUT_MS"]
    env = {key: os.environ[key] for key in allow if key in os.environ}
    env.update(
        {
            "AI_CONFIG_DIR": str(AI_CONFIG_DIR),
            "PI_CODING_AGENT_DIR": str(AI_CONFIG_DIR),
            "PI_CODING_AGENT_SESSION_DIR": str(AI_CONFIG_DIR / "sessions"),
            "PROTOTYPE_API_ROOT": str(paths.API_ROOT),
            "DATA_ROOT": str(paths.DATA_ROOT),  # 桥接子进程按注入的 id 推导落盘目录，必须同根
            "PROTOTYPE_PYTHON": sys.executable,
            "PROTOTYPE_AGENT_STRUCTURED": "1",
        }
    )
    for key, value in os.environ.items():
        if key.startswith("AI_API_KEY_"):
            env[key] = value
    return env


# ---------------------------------------------------------------- 视图模型


def load_config() -> dict[str, Any]:
    """返回给配置页的结构。密钥只回是否已配置。"""
    models = _read_json(MODELS_PATH, {"providers": {}})
    settings = _read_json(SETTINGS_PATH, {})
    env = _read_env(ENV_PATH)
    providers = []
    for pid, raw in (models.get("providers") or {}).items():
        if not isinstance(raw, dict):
            continue
        api_key_expr = str(raw.get("apiKey") or "")
        env_var = api_key_expr[1:] if api_key_expr.startswith("$") else provider_key_var(pid)
        key_ready = bool(env_var and (env.get(env_var) or os.environ.get(env_var))) or bool(
            api_key_expr and not api_key_expr.startswith("$")
        )
        providers.append(
            {
                "id": pid,
                "name": raw.get("name") or pid,
                "baseUrl": raw.get("baseUrl") or "",
                "api": raw.get("api") or "openai-completions",
                "apiKeyVar": env_var,
                "apiKey": ai_decision_config.masked_key_status(key_ready),
                "models": [
                    {
                        "id": m.get("id") or "",
                        "name": m.get("name") or m.get("id") or "",
                        "contextWindow": m.get("contextWindow") or 128000,
                        "maxTokens": m.get("maxTokens") or 16384,
                    }
                    for m in (raw.get("models") or [])
                    if isinstance(m, dict)
                ],
            }
        )
    mcp_doc = _read_json(ai_config_mcp.MCP_PATH, {"mcpServers": {}})
    raw_mcp = mcp_doc.get("mcpServers") or {}
    mcp_summary = [
        {"name": str(k), "enabled": v.get("enabled") is not False}
        for k, v in raw_mcp.items()
        if isinstance(v, dict)
    ]
    return {
        "providers": providers,
        "defaults": {
            "provider": settings.get("defaultProvider") or "",
            "model": settings.get("defaultModel") or "",
            "thinkingLevel": settings.get("defaultThinkingLevel") or "medium",
        },
        "agentConfigs": ai_agent_profiles.build_agent_configs_view(settings, mcp_summary),
        "decisionModel": ai_decision_config.build_decision_model_view(
            settings, models.get("providers") or {}, env
        ),
        "paths": {
            "models": os.path.relpath(MODELS_PATH, paths.REPO_ROOT),
            "settings": os.path.relpath(SETTINGS_PATH, paths.REPO_ROOT),
            "env": os.path.relpath(ENV_PATH, paths.REPO_ROOT),
        },
        "options": {
            "thinkingLevels": THINKING_LEVELS,
            "apis": SUPPORTED_APIS,
        },
    }


def provider_matches(provider_id: str, base_url: str) -> bool:
    """provider_id 与地址是否属于同一个已保存 provider。

    只有这种情况才把已保存的凭据发出去：否则表单里改一个地址，
    这个 provider 的密钥就被送到别的地址去了。
    """
    providers = _read_json(MODELS_PATH, {}).get("providers") or {}
    raw = providers.get(provider_id)
    if not isinstance(raw, dict) or not raw.get("baseUrl"):
        return False
    return _norm_url(raw["baseUrl"]) == _norm_url(base_url)


def save_config(payload: dict) -> dict[str, Any]:
    clean = validate(payload)
    models_doc = _read_json(MODELS_PATH, {"providers": {}})
    original: dict[str, dict[str, Any]] = models_doc.get("providers") or {}

    providers: dict[str, Any] = {}
    env_values: dict[str, str] = {}
    for item in clean["providers"]:
        # 保留原 provider 上页面不管理的字段（headers/compat 等），只覆盖可编辑项
        raw_existing = original.get(item["id"])
        existing: dict[str, Any] = raw_existing if isinstance(raw_existing, dict) else {}
        entry = dict(existing)
        entry.update({"name": item["name"], "baseUrl": item["baseUrl"], "api": item["api"]})
        key_var = provider_key_var(item["id"])
        entry["apiKey"] = f"${key_var}"
        entry.setdefault("authHeader", True)
        if item.get("apiKey"):
            env_values[key_var] = item["apiKey"]
        old_models = {m.get("id"): m for m in (existing.get("models") or []) if isinstance(m, dict)}
        merged_models = []
        for model in item["models"]:
            base = dict(old_models.get(model["id"]) or {})
            base.update(
                {
                    "id": model["id"],
                    "name": model["name"],
                    "input": base.get("input") or ["text"],
                    "contextWindow": model["contextWindow"],
                    "maxTokens": model["maxTokens"],
                }
            )
            base.setdefault("cost", {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0})
            merged_models.append(base)
        entry["models"] = merged_models
        providers[item["id"]] = entry
    models_doc["providers"] = providers
    _write_json(MODELS_PATH, models_doc)

    settings = _read_json(SETTINGS_PATH, {})
    if clean["defaults"]["provider"]:
        settings["defaultProvider"] = clean["defaults"]["provider"]
    if clean["defaults"]["model"]:
        settings["defaultModel"] = clean["defaults"]["model"]
    settings["defaultThinkingLevel"] = clean["defaults"]["thinkingLevel"]
    ai_agent_profiles.apply_agent_overrides(settings, clean)
    ai_decision_config.apply_decision_model(settings, clean, env_values)
    _write_json(SETTINGS_PATH, settings)

    # 清理已删除 provider 遗留的密钥变量，避免 .env 无限膨胀
    env = _read_env(ENV_PATH)
    active_vars = {provider_key_var(item["id"]) for item in clean["providers"]}
    for var in env:
        if var.startswith("AI_API_KEY_") and var not in active_vars:
            env_values[var] = ""
    if env_values:
        _write_env(ENV_PATH, env_values)

    return {"ok": True, "data": load_config()}


def save_single_agent_override(agent_id: str, payload: Any) -> dict[str, Any]:
    """独立保存单个专职智能体的模型与思考强度覆写，不影响供应商与全局默认。"""
    providers_doc = _read_json(MODELS_PATH, {"providers": {}}).get("providers") or {}
    clean_providers = [
        {
            "id": str(pid),
            "models": [
                {"id": str(m.get("id") or "")}
                for m in (raw.get("models") or [])
                if isinstance(m, dict) and m.get("id")
            ],
        }
        for pid, raw in providers_doc.items()
        if isinstance(raw, dict)
    ]
    seen_providers = {item["id"] for item in clean_providers}
    raw_mcp = _read_json(ai_config_mcp.MCP_PATH, {"mcpServers": {}}).get("mcpServers") or {}
    known_mcp_names = {str(k) for k, v in raw_mcp.items() if isinstance(v, dict)}
    settings = _read_json(SETTINGS_PATH, {})
    ai_agent_profiles.apply_single_agent_override(
        settings,
        agent_id,
        payload,
        clean_providers,
        seen_providers,
        known_mcp_names=known_mcp_names,
    )
    _write_json(SETTINGS_PATH, settings)
    return {"ok": True, "data": load_config()}


def clear_api_key(provider_id: str) -> dict[str, Any]:
    providers = _read_json(MODELS_PATH, {"providers": {}}).get("providers") or {}
    raw = providers.get(provider_id)
    if not isinstance(raw, dict):
        raise ConfigError(f"provider 不存在：{provider_id}")
    expr = str(raw.get("apiKey") or "")
    var = expr[1:] if expr.startswith("$") else provider_key_var(provider_id)
    _write_env(ENV_PATH, {var: ""})
    return {"ok": True, "data": load_config()}


# ---------------------------------------------------------------- 远端模型探测


def _resolve_key(provider_id: str, inline_key: str = "") -> str:
    """按优先级取 key：表单临时填的 > 该 provider 的 .env / 进程环境。"""
    if inline_key:
        return inline_key
    providers = _read_json(MODELS_PATH, {"providers": {}}).get("providers") or {}
    raw = providers.get(provider_id)
    if not isinstance(raw, dict):
        return ""
    expr = str(raw.get("apiKey") or "")
    if expr.startswith("$"):
        var = expr[1:]
        env = _read_env(ENV_PATH)
        return env.get(var) or os.environ.get(var, "")
    return expr


# ---------------------------------------------------------------- 端点可达性


def default_provider_endpoint() -> str:
    """返回默认 provider 的 baseUrl；没有配置时返回空串。"""
    settings = _read_json(SETTINGS_PATH, {})
    default_id = str(settings.get("defaultProvider") or "").strip()
    providers = _read_json(MODELS_PATH, {}).get("providers") or {}
    if not isinstance(providers, dict):
        return ""
    if default_id and isinstance(providers.get(default_id), dict):
        return str(providers[default_id].get("baseUrl") or "")
    # 没指定默认 provider 时，只有唯一 provider 才能确定
    if len(providers) == 1:
        only = next(iter(providers.values()))
        if isinstance(only, dict):
            return str(only.get("baseUrl") or "")
    return ""


def probe_endpoint(base_url: str, timeout: float = 2.5) -> dict[str, Any]:
    """TCP 探测 host:port 是否可连。只判断可达性，不判断凭据或协议。"""
    import socket
    import urllib.parse

    raw = str(base_url or "").strip()
    if not raw:
        return {"ok": False, "error": "没有配置 provider 地址"}
    if "://" not in raw:
        raw = "http://" + raw
    parsed = urllib.parse.urlparse(raw)
    host = parsed.hostname or ""
    if not host:
        return {"ok": False, "error": f"无法从地址解析主机：{base_url}"}
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return {"ok": True, "host": host, "port": port}
    except OSError as exc:
        return {
            "ok": False,
            "host": host,
            "port": port,
            "error": f"连不上模型端点 {host}:{port}（{exc.__class__.__name__}）。"
            "检查是否连着内网 / VPN、接口地址是否仍有效，或在设置里换一个可用模型。",
        }


def default_model_ref() -> str:
    return ai_agent_profiles.resolve_agent_model_ref(_read_json(SETTINGS_PATH, {}))


def agent_model_ref(agent_id: str | None = None) -> str:
    return ai_agent_profiles.resolve_agent_model_ref(_read_json(SETTINGS_PATH, {}), agent_id)


def agent_thinking_level(agent_id: str | None = None, fallback: str = "medium") -> str:
    return ai_agent_profiles.resolve_agent_thinking(
        _read_json(SETTINGS_PATH, {}), agent_id, fallback
    )


def resolve_model_ref(
    ref: str | None = None, *, agent_id: str | None = None
) -> tuple[str, str, str]:
    if not (MODELS_PATH.exists() and SETTINGS_PATH.exists()):
        return "", "", "共享 AI 配置不完整，请先在 Agent 配置中完成模型设置"
    model_ref = str(ref or agent_model_ref(agent_id)).strip()
    if not model_ref:
        return "", "", "未设置默认模型，请先在 Agent 配置中选择 provider/model"
    from app.services.ai_connectivity_service import resolve_model_ref_from_docs

    providers = _read_json(MODELS_PATH, {"providers": {}}).get("providers") or {}
    preferred = str(_read_json(SETTINGS_PATH, {}).get("defaultProvider") or "").strip()
    return resolve_model_ref_from_docs(model_ref, providers, preferred)


def model_available(ref: str | None = None, *, agent_id: str | None = None) -> tuple[bool, str]:
    _, _, reason = resolve_model_ref(ref, agent_id=agent_id)
    return (not reason), reason
