"""全局 AI 链路真实连通性探测。

通过与业务 Agent 相同的 Node Pi 运行时（probe-cli.js）发起一次最小对话探测，
验证 .env 密钥加载、models.json 解析、模型对象构造、思考档位透传与真实响应耗时。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from app.prototype import paths
from app.services import ai_config_service
from app.services.ai_config_validation import THINKING_LEVELS
from app.services.ai_requirement_reply import classify_node_model_error


def _provider_model_ids(provider: Any) -> set[str]:
    if not isinstance(provider, dict):
        return set()
    return {
        str(item.get("id"))
        for item in (provider.get("models") or [])
        if isinstance(item, dict) and item.get("id")
    }


def resolve_model_ref_from_docs(
    model_ref: str, providers: Any, preferred: str
) -> tuple[str, str, str]:
    """把 provider/model 或自带斜杠的裸模型 ID 解析为 (provider_id, model_id, error)。"""
    if not isinstance(providers, dict):
        return "", "", "共享 AI 模型配置格式无效"
    slash = model_ref.find("/")
    if slash >= 0 and isinstance(providers.get(model_ref[:slash]), dict):
        provider_id, model_id = model_ref[:slash], model_ref[slash + 1 :]
        if model_id not in _provider_model_ids(providers[provider_id]):
            return "", "", f"模型 {model_ref} 不在共享 AI 配置中"
        return provider_id, model_id, ""

    matches = [pid for pid, p in providers.items() if model_ref in _provider_model_ids(p)]
    if preferred and preferred in matches:
        return preferred, model_ref, ""
    if len(matches) == 1:
        return matches[0], model_ref, ""
    if len(matches) > 1:
        return "", "", f"模型 {model_ref} 在多个 provider 中存在，请使用 provider/model 指定"
    if slash >= 0:
        return "", "", f"模型 {model_ref} 不在共享 AI 配置中（provider 不存在）"
    return "", "", f"模型 {model_ref} 不在共享 AI 配置中"


def _normalize_ref(provider_id: str, model_id: str) -> str:
    pid = provider_id.strip()
    mid = model_id.strip()
    if pid and mid:
        return f"{pid}/{mid}"
    return mid or ai_config_service.default_model_ref()


def test_model_connection(
    *,
    provider_id: str = "",
    model_id: str = "",
    thinking_level: str = "",
    timeout_seconds: int = 25,
) -> dict[str, Any]:
    """执行一次真实模型最小探测，返回结构化诊断结果（绝不回传明文密钥或堆栈）。"""
    ref = _normalize_ref(provider_id, model_id)
    resolved_pid, resolved_mid, reason = ai_config_service.resolve_model_ref(ref)
    if reason:
        return {
            "ok": False,
            "model": ref,
            "thinkingLevel": thinking_level or "",
            "latencyMs": 0,
            "thinkingChars": 0,
            "error": reason,
        }

    level = thinking_level.strip()
    if level and level not in THINKING_LEVELS:
        return {
            "ok": False,
            "model": f"{resolved_pid}/{resolved_mid}",
            "thinkingLevel": level,
            "latencyMs": 0,
            "thinkingChars": 0,
            "error": f"思考强度不受支持：{level}",
        }

    node = shutil.which("node")
    cli = paths.AGENT_CODE_DIR / "shared" / "src" / "probe-cli.js"
    if not node or not cli.exists():
        return {
            "ok": False,
            "model": f"{resolved_pid}/{resolved_mid}",
            "thinkingLevel": level,
            "latencyMs": 0,
            "thinkingChars": 0,
            "error": "未找到 Node.js 或模型探测入口，无法执行连通测试",
        }

    payload = {
        "model": f"{resolved_pid}/{resolved_mid}",
        "thinkingLevel": level,
        "timeoutMs": max(5000, (timeout_seconds - 3) * 1000),
    }
    try:
        proc = subprocess.run(
            [node, str(cli)],
            cwd=paths.AGENT_CODE_DIR,
            env=ai_config_service.agent_env(),
            input=json.dumps(payload, ensure_ascii=False),
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "model": f"{resolved_pid}/{resolved_mid}",
            "thinkingLevel": level,
            "latencyMs": timeout_seconds * 1000,
            "thinkingChars": 0,
            "error": (
                f"模型探测超时（超过 {timeout_seconds} 秒无完整返回），请检查网关或调低思考强度"
            ),
        }
    except OSError:
        return {
            "ok": False,
            "model": f"{resolved_pid}/{resolved_mid}",
            "thinkingLevel": level,
            "latencyMs": 0,
            "thinkingChars": 0,
            "error": "无法启动模型探测进程",
        }

    try:
        result = json.loads(proc.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError, TypeError):
        return {
            "ok": False,
            "model": f"{resolved_pid}/{resolved_mid}",
            "thinkingLevel": level,
            "latencyMs": 0,
            "thinkingChars": 0,
            "error": "模型探测未返回有效结果，请检查后端日志",
        }

    if not isinstance(result, dict):
        return {
            "ok": False,
            "model": f"{resolved_pid}/{resolved_mid}",
            "thinkingLevel": level,
            "latencyMs": 0,
            "thinkingChars": 0,
            "error": "模型探测返回格式异常",
        }

    if result.get("ok") is True:
        return {
            "ok": True,
            "model": str(result.get("model") or f"{resolved_pid}/{resolved_mid}"),
            "thinkingLevel": str(result.get("thinkingLevel") or level),
            "latencyMs": int(result.get("latencyMs") or 0),
            "firstTokenMs": int(result.get("firstTokenMs") or 0),
            "thinkingChars": int(result.get("thinkingChars") or 0),
            "replyPreview": str(result.get("replyPreview") or "OK")[:120],
        }

    raw_error = str(result.get("error") or "").strip()
    # 探测自身已生成的清晰中文提示直接透传，底层异常走安全归类
    if raw_error.startswith(("模型已连通", "模型响应超时", "缺少共享", "模型 ")):
        safe_error = raw_error
    else:
        safe_error = classify_node_model_error(raw_error, "模型连通测试失败，请检查配置与凭据")
    return {
        "ok": False,
        "model": str(result.get("model") or f"{resolved_pid}/{resolved_mid}"),
        "thinkingLevel": str(result.get("thinkingLevel") or level),
        "latencyMs": int(result.get("latencyMs") or 0),
        "firstTokenMs": result.get("firstTokenMs"),
        "thinkingChars": int(result.get("thinkingChars") or 0),
        "error": safe_error,
    }
