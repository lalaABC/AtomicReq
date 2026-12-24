"""全局 AI 配置的校验与远端模型探测。

从 ai_config_service 拆出（复杂度治理）：
- validate / fetch_models 及其逐项校验辅助、_build_mcp_entry；
- ConfigError、provider_key_var、MCP_NAMES 等共享定义。
校验顺序、错误文案、协议重试口径与原实现逐一等价；
ai_config_service 以同名 re-export 保持对外 API 不变。
"""

from __future__ import annotations

import json
import re
from typing import Any


class ConfigError(Exception):
    """配置不合法，信息直接展示给用户。"""


THINKING_LEVELS = ["off", "minimal", "low", "medium", "high"]
SUPPORTED_APIS = [
    "openai-completions",
    "openai-responses",
    "anthropic-messages",
    "google-generative-ai",
]

MCP_NAMES = {
    "codemode",  # 工具不声明给模型，只能从 codemode 脚本调（默认，最收敛）
    "deferred",  # 由 tool_search 载入后再直接调用
    "direct",  # 像内置工具一样直接声明
    "hidden",  # 不可达
}
_MCP_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def provider_key_var(provider_id: str) -> str:
    """每个 provider 一个独立环境变量：AI_API_KEY_<ID>。"""
    slug = re.sub(r"[^A-Za-z0-9]+", "_", str(provider_id)).strip("_").upper()
    return f"AI_API_KEY_{slug}"


def _require(value: Any, label: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ConfigError(f"{label} 不能为空")
    return text


def _check_model_id(mid: str, label: str) -> str:
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in mid):
        raise ConfigError(f"{label} 不能包含换行或控制字符")
    if len(mid) > 256:
        raise ConfigError(f"{label} 长度不能超过 256 个字符")
    return mid


def _check_provider_id(pid: str, label: str) -> str:
    _check_model_id(pid, label)
    if "/" in pid:
        raise ConfigError(f"{label} 不能包含斜杠 /")
    return pid


# ---------------------------------------------------------------- 校验


def _validate_provider_models(pid: str, models: list[Any]) -> list[dict]:
    clean_models: list[dict] = []
    model_ids: set[str] = set()
    for model in models:
        mid = _check_model_id(_require(model.get("id"), f"provider {pid} 的模型 ID"), "模型 ID")
        if mid in model_ids:
            raise ConfigError(f"provider {pid} 的模型 ID 重复：{mid}")
        model_ids.add(mid)
        try:
            context = int(model.get("contextWindow") or 128000)
            max_tokens = int(model.get("maxTokens") or 16384)
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"模型 {mid} 的上下文或输出上限必须是整数") from exc
        if context <= 0 or max_tokens <= 0:
            raise ConfigError(f"模型 {mid} 的上下文与输出上限必须为正数")
        clean_models.append(
            {
                "id": mid,
                "name": str(model.get("name") or mid),
                "contextWindow": context,
                "maxTokens": max_tokens,
            }
        )
    return clean_models


def _validate_provider_entry(index: int, raw: Any, seen: set[str]) -> dict:
    if not isinstance(raw, dict):
        raise ConfigError(f"第 {index} 个 provider 不是对象")
    pid = _check_provider_id(
        _require(raw.get("id"), f"第 {index} 个 provider 的 ID"), "provider ID"
    )
    if pid in seen:
        raise ConfigError(f"provider ID 重复：{pid}")
    seen.add(pid)
    base_url = _require(raw.get("baseUrl"), f"provider {pid} 的 baseUrl")
    if not base_url.startswith(("http://", "https://")):
        raise ConfigError(f"provider {pid} 的 baseUrl 必须以 http:// 或 https:// 开头")
    api = str(raw.get("api") or "openai-completions")
    if api not in SUPPORTED_APIS:
        raise ConfigError(f"provider {pid} 的 api 不受支持：{api}")

    models = raw.get("models")
    if not isinstance(models, list) or not models:
        raise ConfigError(
            f"provider {pid} 还没有模型。两种补法：\n"
            "  1) 点「拉取远端列表」，从接口自动填入\n"
            "  2) 点「手动添加」，直接填模型 ID（如 gpt-4o）\n"
            "接口连不上时用第 2 种，模型 ID 可以手填。"
        )
    return {
        "id": pid,
        "name": str(raw.get("name") or pid),
        "baseUrl": base_url,
        "api": api,
        "apiKey": str(raw.get("apiKey") or "").strip(),
        "models": _validate_provider_models(pid, models),
    }


def _validate_defaults(
    clean_providers: list[dict],
    seen: set[str],
    *,
    provider: str,
    model: str,
    thinking: str,
) -> dict:
    if provider and provider not in seen:
        raise ConfigError(f"默认 provider 不在清单里：{provider}")
    if model:
        available = {
            m["id"]
            for p in clean_providers
            if not provider or p["id"] == provider
            for m in p["models"]
        }
        if model not in available:
            raise ConfigError(f"默认模型 {model} 不在所选 provider 的模型清单里")
    if thinking not in THINKING_LEVELS:
        raise ConfigError(f"thinking 级别不受支持：{thinking}")
    return {"provider": provider, "model": model, "thinkingLevel": thinking}


def validate(payload: dict) -> dict:
    """校验整份配置，返回规范化后的结构；任何问题都抛 ConfigError。"""
    providers = payload.get("providers")
    if not isinstance(providers, list) or not providers:
        raise ConfigError("至少需要一个 provider")

    seen: set[str] = set()
    clean_providers: list[dict] = []
    for index, raw in enumerate(providers, 1):
        clean_providers.append(_validate_provider_entry(index, raw, seen))

    key_vars: dict[str, str] = {}
    for item in clean_providers:
        var = provider_key_var(item["id"])
        if var in key_vars:
            raise ConfigError(f"provider {item['id']} 与 {key_vars[var]} 的密钥变量名冲突：{var}")
        key_vars[var] = item["id"]

    defaults = payload.get("defaults") or {}
    clean_defaults = _validate_defaults(
        clean_providers,
        seen,
        provider=str(defaults.get("provider") or "").strip(),
        model=str(defaults.get("model") or "").strip(),
        thinking=str(defaults.get("thinkingLevel") or "medium"),
    )
    from app.services.ai_agent_profiles import validate_agent_overrides
    from app.services.ai_decision_config import validate_decision_model

    clean_overrides = validate_agent_overrides(payload.get("agentOverrides"), clean_providers, seen)
    clean_decision = validate_decision_model(payload.get("decisionModel"), seen)
    result: dict[str, Any] = {"providers": clean_providers, "defaults": clean_defaults}
    if clean_overrides is not None:
        result["agentOverrides"] = clean_overrides
    if clean_decision is not None:
        result["decisionModel"] = clean_decision
    return result


# ---------------------------------------------------------------- 远端模型探测


def _http_get_json(url: str, api_key: str, timeout: float) -> dict:
    """发一次 GET，返回解析后的 JSON。失败抛 ConfigError，信息面向用户。"""
    import urllib.error
    import urllib.request

    headers = {
        "Accept": "application/json",
        # 不少网关会拒绝空或默认的 python-urllib UA（Cloudflare 1010 即此类）
        "User-Agent": "prototype-generator/1.0 (+pi-agent)",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:200]
        except Exception:
            pass
        if exc.code in (401, 403):
            hint = "（凭据无效或未配置）"
            # Cloudflare 1010 之类是按 UA 拦截，不是密钥问题，需要说清楚
            if "1010" in detail or "browser's signature" in detail:
                hint = "（被网关按客户端特征拦截，不是密钥问题；试试换 User-Agent 或改用内网地址）"
            raise ConfigError(
                f"接口返回 {exc.code} {exc.reason}{hint}{('：' + detail) if detail else ''}"
            ) from exc
        raise ConfigError(
            f"接口返回 {exc.code} {exc.reason}{('：' + detail) if detail else ''}"
        ) from exc
    except urllib.error.URLError as exc:
        raise ConfigError(str(exc.reason)) from exc
    except Exception as exc:  # SSL 版本不符等底层错误
        raise ConfigError(f"{type(exc).__name__}: {exc}") from exc

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{url} 返回的不是 JSON，可能不是 OpenAI 兼容接口") from exc


def _norm_url(value: str) -> tuple[str, str, int, str]:
    import urllib.parse

    raw = str(value or "").strip().rstrip("/")
    if "://" not in raw:
        raw = "http://" + raw
    parsed = urllib.parse.urlparse(raw)
    scheme = (parsed.scheme or "http").lower()
    host = (parsed.hostname or "").lower()
    port = parsed.port or (443 if scheme == "https" else 80)
    return scheme, host, port, parsed.path.rstrip("/")


def _models_url(base_url: str) -> str:
    """把 baseUrl 规范成模型列表地址，兼容带不带 /v1 的写法。"""
    base = base_url.rstrip("/")
    if base.endswith("/models"):
        return base
    return f"{base}/models"


def _request_models_payload(
    candidates: list[str], api_key: str, timeout: float
) -> tuple[str, dict]:
    """逐个候选地址请求模型列表；返回 (实际使用的 url, payload)。

    只在"疑似协议不对"时换协议重试，凭据/业务错误直接抛出。
    """
    errors: list[str] = []
    for index, candidate in enumerate(candidates):
        url = _models_url(candidate)
        try:
            payload = _http_get_json(url, api_key, timeout)
            return url, payload
        except ConfigError as exc:
            message = str(exc)
            errors.append(f"{candidate}: {message}")
            looks_protocol_issue = any(
                marker in message
                for marker in (
                    "WRONG_VERSION_NUMBER",
                    "Connection refused",
                    "SSL",
                    "Protocol",
                    "timed out",
                )
            )
            if index > 0 or not looks_protocol_issue:
                if index == 0 and not looks_protocol_issue:
                    raise
                continue
    raise ConfigError(
        "无法连接，已尝试两种协议：\n  "
        + "\n  ".join(errors)
        + "\n检查地址、端口与协议（HTTP 服务不能填 https://）。也可以先「手动添加」模型 ID。"
    )


def _parse_models_payload(payload: Any) -> list[dict]:
    items = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise ConfigError("返回结构里没有 data 数组，可能不是 OpenAI 兼容接口")

    models = []
    for item in items:
        if isinstance(item, str):
            models.append({"id": item, "name": item})
            continue
        if not isinstance(item, dict):
            continue
        mid = str(item.get("id") or "").strip()
        if mid:
            models.append({"id": mid, "name": str(item.get("name") or mid)})
    return models


def fetch_models(base_url: str, api_key: str = "", timeout: float = 12.0) -> dict[str, Any]:
    """请求 OpenAI 兼容的 /models 接口，返回模型 id 列表。

    协议写错是常见失误（服务跑 HTTP 却填了 https），会换协议重试一次——
    但**带着凭据时不降到明文 http**：那等于把密钥发到明文通道上。
    需要换协议请先确认地址，或先手动添加模型 ID。
    """
    base = _require(base_url, "baseUrl").rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ConfigError("baseUrl 必须以 http:// 或 https:// 开头")

    candidates = [base]
    alt = (
        base.replace("https://", "http://", 1)
        if base.startswith("https://")
        else base.replace("http://", "https://", 1)
    )
    # 只有不带凭据时才允许降级/升级协议
    if not api_key:
        candidates.append(alt)

    url, payload = _request_models_payload(candidates, api_key, timeout)
    models = _parse_models_payload(payload)
    models.sort(key=lambda m: m["id"])
    data: dict[str, Any] = {
        "url": url,
        "count": len(models),
        "models": models,
        "baseUrl": url.rsplit("/models", 1)[0],
    }
    if url.rsplit("/models", 1)[0] != base:
        data["note"] = f"原地址协议不通，已自动改用 {data['baseUrl']}"
    return {"ok": True, "data": data}


# ---------------------------------------------------------------- MCP 服务器
#
# pi 从 `agentDir/mcp.json` 读服务器清单（agentDir 由 PI_CODING_AGENT_DIR 固定为
# `agent/.pi/agent`）。这里只做「读写 + 校验」，连接由 pi 的 MCP 扩展负责。


def _build_mcp_entry(index: int, name: str, item: dict[str, Any]) -> dict[str, Any]:
    exposure = str(item.get("exposure") or "codemode")
    if exposure not in MCP_NAMES:
        raise ConfigError(f"{name} 的 exposure 不支持：{exposure}")

    command = str(item.get("command") or "").strip()
    url = str(item.get("url") or "").strip()
    if not command and not url:
        raise ConfigError(f"{name} 需要 command（stdio）或 url（http）")

    entry: dict[str, Any] = {}
    if command:
        entry["command"] = command
        args = item.get("args") or []
        if not isinstance(args, list):
            raise ConfigError(f"{name} 的 args 必须是数组")
        if args:
            entry["args"] = [str(a) for a in args]
    if url:
        entry["type"] = "http"
        entry["url"] = url
        raw_headers = item.get("headers")
        # 面板回传的是「***」占位时不写回，避免把脱敏值当成真凭据
        real_headers = {
            str(k): str(v)
            for k, v in (raw_headers if isinstance(raw_headers, dict) else {}).items()
            if str(v) != "***"
        }
        if real_headers:
            entry["headers"] = real_headers
    if exposure != "codemode":
        entry["exposure"] = exposure
    if item.get("enabled") is False:
        entry["enabled"] = False
    return entry
