"""决策模型自动协议推断、请求构造与连通性探测。

调用时按 Base URL 与模型 ID 自动匹配对应协议（支持 Google Decisions、
StartLux / Magpie System One 及 OpenAI Decisions），并在 404 时按候选顺序自动回退。
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any

import httpx

from app.services.ai_config_validation import ConfigError, _norm_url
from app.services.ai_decision_config import DECISION_KEY_VAR, clean_decision_raw

_PROBE_TEXT = "支持手机号验证码登录。"
_PROBE_QUESTION = "这句话是否描述了一个软件功能需求？"

_ENDPOINT_RULES: dict[str, tuple[str, tuple[str, ...], str]] = {
    "google-decisions": ("/decisions", ("/v1beta", "/v1"), "/v1beta/decisions"),
    "openai-decisions": ("/decisions", ("/v1",), "/v1/decisions"),
    "startlux-systemone": ("/systemone", ("/v1",), "/v1/systemone"),
}


def decision_endpoint_url(protocol: str, base_url: str) -> str:
    """按协议把 Base URL 规范为最终请求地址。"""
    rule = _ENDPOINT_RULES.get(protocol)
    if rule is None:
        raise ConfigError(f"决策模型协议不受支持：{protocol}")
    suffix, version_prefixes, full_path = rule
    base = base_url.strip().rstrip("/")
    if protocol == "google-decisions" and base.endswith("/openai"):
        base = base[: -len("/openai")].rstrip("/")
    if base.endswith(suffix):
        return base
    if base.endswith(version_prefixes):
        return f"{base}{suffix}"
    return f"{base}{full_path}"


def infer_protocol_candidates(base_url: str, model: str) -> list[str]:
    """根据地址与模型自动推断协议优先级，免去用户手选。"""
    lower_url = base_url.strip().lower().rstrip("/")
    lower_model = model.strip().lower()
    if lower_url.endswith("/systemone"):
        return ["startlux-systemone"]
    if lower_url.endswith("/decisions"):
        if "googleapis.com" in lower_url:
            return ["google-decisions"]
        return ["openai-decisions"]
    if "generativelanguage.googleapis.com" in lower_url:
        return ["google-decisions"]
    if "api.openai.com" in lower_url:
        return ["openai-decisions"]
    # 本地网关（如 Magpie）与 StartLux 服务原生支持 /v1/systemone；404 时自动回退到 /decisions
    if "gemini" in lower_model and "127.0.0.1" not in lower_url and "localhost" not in lower_url:
        return ["startlux-systemone", "google-decisions", "openai-decisions"]
    return ["startlux-systemone", "openai-decisions"]


def resolve_decision_runtime(
    settings: dict[str, Any],
    providers: dict[str, Any],
    env: dict[str, str],
    resolve_provider_key: Callable[[str], str],
    override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """解析决策模型实际调用参数（支持表单临时测试与安全凭据隔离）。"""
    saved = clean_decision_raw(settings.get("decisionModel"))
    current = clean_decision_raw(override) if override is not None else saved
    provider_id = current["providerId"]
    model = current["model"]

    if provider_id:
        provider_obj = providers.get(provider_id)
        if not isinstance(provider_obj, dict):
            raise ConfigError(f"所选供应商不存在：{provider_id}")
        base_url = str(provider_obj.get("baseUrl") or "").strip().rstrip("/")
        api_key = current["apiKey"] or resolve_provider_key(provider_id)
    else:
        base_url = current["baseUrl"]
        saved_key = env.get(DECISION_KEY_VAR) or os.environ.get(DECISION_KEY_VAR, "")
        same_target = bool(saved["baseUrl"] and base_url) and (
            _norm_url(saved["baseUrl"]) == _norm_url(base_url)
        )
        api_key = current["apiKey"] or (saved_key if same_target else "")

    if not base_url:
        raise ConfigError("请先配置决策模型的 Base URL 或选择关联供应商")
    if not base_url.startswith(("http://", "https://")):
        raise ConfigError("决策模型 Base URL 必须以 http:// 或 https:// 开头")

    protocols = infer_protocol_candidates(base_url, model)
    primary = protocols[0]
    if primary != "startlux-systemone" and not model:
        raise ConfigError("请先填写决策模型 ID")

    return {
        "enabled": current["enabled"],
        "protocol": primary,
        "protocols": protocols,
        "providerId": provider_id,
        "baseUrl": base_url,
        "endpoint": decision_endpoint_url(primary, base_url),
        "model": model,
        "apiKey": api_key,
    }


def _build_decision_request(
    protocol: str,
    endpoint: str,
    model: str,
    api_key: str,
    input_data: str | dict[str, Any],
    questions: dict[str, dict[str, Any]],
) -> tuple[str, dict[str, str], dict[str, Any]]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}

    if protocol == "google-decisions":
        if api_key:
            if "generativelanguage.googleapis.com" in endpoint.lower():
                headers["x-goog-api-key"] = api_key
            else:
                headers["Authorization"] = f"Bearer {api_key}"
                headers["x-goog-api-key"] = api_key
        return endpoint, headers, {"model": model, "input": input_data, "questions": questions}

    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    if protocol == "startlux-systemone":
        payload: dict[str, Any] = {
            "state": input_data,
            "questions": questions,
        }
        if model:
            payload["model"] = model
        return endpoint, headers, payload

    return endpoint, headers, {"model": model, "input": input_data, "questions": questions}


def _safe_http_error(status_code: int, raw_text: str) -> str:
    snippet = raw_text.strip().replace("\n", " ")[:180]
    if status_code in (401, 403):
        return f"认证失败（HTTP {status_code}），请检查决策模型 API Key 或路由权限：{snippet}"
    if status_code == 404:
        return f"接口地址不存在（HTTP 404）：{snippet or '请确认 Base URL 是否正确'}"
    if status_code == 429:
        return "请求过于频繁或触发限流（HTTP 429），请稍后重试"
    if status_code >= 500:
        return f"决策模型服务端异常（HTTP {status_code}）：{snippet or '请检查网关状态'}"
    return f"请求被拒绝（HTTP {status_code}）：{snippet or '请检查模型 ID 或配置'}"


def _extract_probe_probability(data: Any) -> float | None:
    if not isinstance(data, dict):
        return None
    answers = data.get("answers")
    if not isinstance(answers, dict):
        return None
    ans = answers.get("is_requirement")
    if not isinstance(ans, dict):
        return None
    for key in ("noul", "probability", "score"):
        val = ans.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return round(float(val), 4)
    return None


def _post_once(
    protocol: str,
    endpoint: str,
    runtime: dict[str, Any],
    input_data: str | dict[str, Any],
    questions: dict[str, dict[str, Any]],
    timeout_seconds: float,
) -> tuple[httpx.Response, int]:
    url, headers, payload = _build_decision_request(
        protocol, endpoint, runtime["model"], runtime["apiKey"], input_data, questions
    )
    started = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            response = client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException as exc:
        raise ConfigError(f"决策模型响应超时（超过 {int(timeout_seconds)} 秒）") from exc
    except httpx.HTTPError as exc:
        raise ConfigError(f"无法连接决策模型接口：{exc}") from exc
    return response, round((time.perf_counter() - started) * 1000)


def invoke_decision(
    runtime: dict[str, Any],
    input_data: str | dict[str, Any],
    questions: dict[str, dict[str, Any]],
    *,
    timeout_seconds: float = 20.0,
) -> tuple[dict[str, Any], int]:
    """向已解析的决策模型发起单次判定请求，404 时按候选协议顺序自动回退。"""
    candidates = list(runtime.get("protocols") or [runtime["protocol"]])
    last_response: httpx.Response | None = None
    used_protocol = candidates[0]
    used_endpoint = runtime["endpoint"]
    latency_ms = 0

    for idx, proto in enumerate(candidates):
        endpoint = decision_endpoint_url(proto, runtime["baseUrl"])
        resp, latency_ms = _post_once(
            proto, endpoint, runtime, input_data, questions, timeout_seconds
        )
        used_protocol, used_endpoint, last_response = proto, endpoint, resp
        if resp.status_code == 404 and idx + 1 < len(candidates):
            continue
        break

    assert last_response is not None
    runtime["protocol"] = used_protocol
    runtime["endpoint"] = used_endpoint
    if last_response.status_code >= 400:
        raise ConfigError(_safe_http_error(last_response.status_code, last_response.text))
    try:
        data = last_response.json()
    except ValueError as exc:
        raise ConfigError("决策模型返回的不是合法 JSON，请检查接口地址") from exc
    if not isinstance(data, dict):
        raise ConfigError("决策模型返回结构异常")
    return data, latency_ms


def _probe_error(protocol: str, model: str, endpoint: str, error: str) -> dict[str, Any]:
    return {
        "ok": False,
        "protocol": protocol,
        "model": model,
        "endpoint": endpoint,
        "latencyMs": 0,
        "sampleProbability": None,
        "error": error,
    }


def test_decision_connection(
    settings: dict[str, Any],
    providers: dict[str, Any],
    env: dict[str, str],
    resolve_provider_key: Callable[[str], str],
    override: dict[str, Any] | None = None,
    *,
    timeout_seconds: float = 15.0,
) -> dict[str, Any]:
    """执行一次最小是非题探测，验证决策模型地址、密钥与延迟。"""
    try:
        runtime = resolve_decision_runtime(settings, providers, env, resolve_provider_key, override)
    except ConfigError as exc:
        source = override if override is not None else settings.get("decisionModel")
        raw = clean_decision_raw(source)
        return _probe_error("", raw["model"], "", str(exc))

    questions = {"is_requirement": {"type": "noul", "instructions": _PROBE_QUESTION}}
    try:
        data, latency_ms = invoke_decision(
            runtime, _PROBE_TEXT, questions, timeout_seconds=timeout_seconds
        )
    except ConfigError as exc:
        return _probe_error(runtime["protocol"], runtime["model"], runtime["endpoint"], str(exc))

    return {
        "ok": True,
        "protocol": runtime["protocol"],
        "model": runtime["model"],
        "endpoint": runtime["endpoint"],
        "latencyMs": latency_ms,
        "sampleProbability": _extract_probe_probability(data),
        "error": "",
    }


def run_decision_test(override: dict[str, Any] | None = None) -> dict[str, Any]:
    from app.services import ai_config_service

    providers = (
        ai_config_service._read_json(ai_config_service.MODELS_PATH, {"providers": {}}).get(
            "providers"
        )
        or {}
    )
    return test_decision_connection(
        ai_config_service._read_json(ai_config_service.SETTINGS_PATH, {}),
        providers,
        ai_config_service._read_env(ai_config_service.ENV_PATH),
        ai_config_service._resolve_key,
        override,
    )
