"""原型运行 SSE 协议解析与执行轨迹收集辅助模块。"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncGenerator
from typing import Any

from app.models import PrototypeRun
from app.services import ai_config_service

logger = logging.getLogger(__name__)

PLAN_PAGES_MARKER = "@@PLAN_PAGES@@"
SHARED_COMPONENTS_MARKER = "@@SHARED_COMPONENTS@@"
SKILLS_LOADED_MARKER = "@@SKILLS_LOADED@@"
PAGE_STARTED_MARKER = "@@PAGE_STARTED@@"
PAGE_WRITTEN_MARKER = "@@PAGE_WRITTEN@@"
PAGE_FAILED_MARKER = "@@PAGE_FAILED@@"
PARTIAL_FAILED_MARKER = "@@PARTIAL_FAILED@@"
RUN_TRACE_MARKER = "@@RUN_TRACE@@"
HEARTBEAT_MARKER = "@@HEARTBEAT@@"
KEEPALIVE_SECONDS = 15.0
IDLE_TIMEOUT_SECONDS = 120.0


def sse_event(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


SAFE_LOG_PREFIXES = ("[tool] ", "[page] ", "[plan] ", "[stage] ")


def is_safe_log_line(line: str) -> bool:
    """只放行已知安全前缀的进度行，避免子进程原始 stderr/堆栈透传浏览器。"""
    return line.startswith(SAFE_LOG_PREFIXES)


def new_trace() -> dict[str, Any]:
    return {
        "model": ai_config_service.agent_model_ref("prototype-agent"),
        "modelsByAgent": {},
        "thinkingByAgent": {},
        "skillsAvailable": [],
        "customSkillsInjected": [],
        "skillsRead": [],
        "toolCalls": [],
        "pagesWritten": [],
        "failedPages": [],
        "warnings": [],
        "sharedComponents": [],
        "durationMs": 0,
    }


def _parse_marker(line: str, marker: str) -> dict[str, Any] | None:
    if not line.startswith(marker):
        return None
    try:
        parsed = json.loads(line[len(marker) :])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _handle_plan_pages(line: str, mode: str) -> str | None:
    payload = _parse_marker(line, PLAN_PAGES_MARKER)
    pages = payload.get("pages") if payload else None
    if not isinstance(pages, list):
        return None
    brief = [
        {
            key: page.get(key)
            for key in ("id", "name", "title", "module", "navHidden")
            if page.get(key) is not None
        }
        for page in pages
        if isinstance(page, dict) and page.get("id")
    ]
    return sse_event({"type": "pages", "mode": mode, "data": brief})


def _handle_skills_loaded(payload: dict[str, Any], mode: str, trace: dict[str, Any]) -> str:
    trace["skillsAvailable"] = payload.get("available") or []
    trace["customSkillsInjected"] = payload.get("custom") or []
    return sse_event({"type": "skills_loaded", "mode": mode, "data": payload})


def _record_agent_model(trace: dict[str, Any], payload: dict[str, Any]) -> None:
    agent_id = str(payload.get("agentId") or "").strip()
    model = str(payload.get("model") or "").strip()
    thinking = str(payload.get("thinkingLevel") or "").strip()
    if agent_id and thinking:
        trace.setdefault("thinkingByAgent", {})[agent_id] = thinking
    if agent_id and model:
        by_agent = trace.setdefault("modelsByAgent", {})
        by_agent[agent_id] = model
        unique_models = list(dict.fromkeys(by_agent.values()))
        trace["model"] = (
            unique_models[0]
            if len(unique_models) == 1
            else " / ".join(f"{k}:{v}" for k, v in by_agent.items())
        )


def _handle_page_written(payload: dict[str, Any], mode: str, trace: dict[str, Any]) -> str:
    pid = str(payload.get("id") or "")
    if pid and pid not in trace["pagesWritten"]:
        trace["pagesWritten"].append(pid)
    if pid:
        trace["failedPages"] = [
            row for row in (trace.get("failedPages") or []) if row.get("id") != pid
        ]
    _record_agent_model(trace, payload)
    raw_warnings = payload.get("warnings")
    if isinstance(raw_warnings, list) and raw_warnings:
        stored = trace.setdefault("warnings", [])
        for w in raw_warnings:
            entry = f"{pid}: {w}" if pid else str(w)
            if entry not in stored and len(stored) < 30:
                stored.append(entry)
    return sse_event({"type": "page_written", "mode": mode, "data": payload})


def _handle_page_failed(payload: dict[str, Any], mode: str, trace: dict[str, Any]) -> str:
    pid = str(payload.get("id") or "").strip()
    _record_agent_model(trace, payload)
    if pid:
        failed = trace.setdefault("failedPages", [])
        if not any(row.get("id") == pid for row in failed):
            failed.append(
                {
                    "id": pid,
                    "title": str(payload.get("title") or pid),
                    "error": str(payload.get("error") or "")[:300],
                    "agentId": str(payload.get("agentId") or ""),
                    "model": str(payload.get("model") or ""),
                    "thinkingLevel": str(payload.get("thinkingLevel") or ""),
                }
            )
    return sse_event({"type": "page_failed", "mode": mode, "data": payload})


def _handle_partial_failed(payload: dict[str, Any], mode: str, trace: dict[str, Any]) -> str:
    raw_failed = payload.get("failedPages")
    if isinstance(raw_failed, list):
        trace["partialFailedIds"] = [str(x).strip() for x in raw_failed if str(x).strip()]
    return sse_event({"type": "partial_failed", "mode": mode, "data": payload})


def _handle_run_trace(payload: dict[str, Any], _mode: str, trace: dict[str, Any]) -> None:
    trace["toolCalls"].append(payload)
    skill_path = str(payload.get("skillPath") or "").strip()
    if skill_path and skill_path not in trace["skillsRead"]:
        trace["skillsRead"].append(skill_path)
    return None


def _handle_shared_components(payload: dict[str, Any], mode: str, trace: dict[str, Any]) -> str:
    items = payload.get("components")
    if isinstance(items, list):
        trace["sharedComponents"] = [
            {
                key: item.get(key)
                for key in ("id", "name", "kind", "usedBy", "description")
                if item.get(key) is not None
            }
            for item in items
            if isinstance(item, dict) and item.get("id")
        ]
    return sse_event(
        {
            "type": "shared_components",
            "mode": mode,
            "data": {
                "components": trace["sharedComponents"],
                "dataKeys": payload.get("dataKeys") or [],
            },
        }
    )


def _passthrough_event(event_type: str):
    def _emit(payload: dict[str, Any], mode: str, _trace: dict[str, Any]) -> str:
        return sse_event({"type": event_type, "mode": mode, "data": payload})

    return _emit


def _handle_heartbeat(payload: dict[str, Any], mode: str, _trace: dict[str, Any]) -> str:
    return sse_event({"type": "heartbeat", "mode": mode, "data": payload})


_MARKER_HANDLERS = (
    (SHARED_COMPONENTS_MARKER, _handle_shared_components),
    (SKILLS_LOADED_MARKER, _handle_skills_loaded),
    (PAGE_STARTED_MARKER, _passthrough_event("page_started")),
    (PAGE_WRITTEN_MARKER, _handle_page_written),
    (PAGE_FAILED_MARKER, _handle_page_failed),
    (PARTIAL_FAILED_MARKER, _handle_partial_failed),
    (RUN_TRACE_MARKER, _handle_run_trace),
    (HEARTBEAT_MARKER, _handle_heartbeat),
)


def consume_structured_line(line: str, mode: str, trace: dict[str, Any]) -> tuple[bool, str | None]:
    """解析 agent 输出的结构化行；返回 `(是否已拦截, 可选 SSE 字符串)`。"""
    if line.startswith(PLAN_PAGES_MARKER):
        return True, _handle_plan_pages(line, mode)

    for marker, handler in _MARKER_HANDLERS:
        if line.startswith(marker):
            payload = _parse_marker(line, marker)
            return True, (handler(payload, mode, trace) if payload else None)

    return False, None


def safe_error_message(log_lines: list[str], code: int) -> str:
    """提取模型/工具显式错误行，不把原始异常栈或 stderr 透传给浏览器。"""
    for line in reversed(log_lines):
        if line.startswith("[error] "):
            return line[len("[error] ") :].strip()[:300]
        if line.startswith("MODEL_UNAVAILABLE:"):
            return line[:300]
    logger.warning("原型生成子进程异常退出 code=%s tail=%s", code, " | ".join(log_lines[-5:]))
    return "原型生成未能完成，请重试或缩小本次生成页面数量"


async def pump_agent_output(
    proc: asyncio.subprocess.Process,
    run: PrototypeRun,
    trace: dict[str, Any],
    log_lines: list[str],
    *,
    started: float,
    timeout_seconds: int,
    idle_timeout_seconds: float = IDLE_TIMEOUT_SECONDS,
) -> AsyncGenerator[tuple[str, Any], None]:
    """逐行消费子进程输出：产出 ("chunk", SSE) 与最后的 ("exit", 退出码)。"""
    assert proc.stdout is not None
    last_activity = started
    while True:
        now = time.monotonic()
        total_remaining = timeout_seconds - (now - started)
        idle_remaining = idle_timeout_seconds - (now - last_activity)
        if total_remaining <= 0 or idle_remaining <= 0:
            proc.kill()
            await proc.wait()
            if idle_remaining <= 0 and total_remaining > 0:
                err = (
                    f"[error] 模型连续 {int(idle_timeout_seconds)} 秒无输出响应，"
                    "已提前终止生成；请检查模型连通性或切换更快模型后重试"
                )
            else:
                err = (
                    f"[error] 生成超过总时长上限（{timeout_seconds} 秒），"
                    "请缩小单次页数或切换更快模型后重试"
                )
            log_lines.append(err)
            yield "exit", 124
            return
        wait_limit = min(KEEPALIVE_SECONDS, total_remaining, idle_remaining)
        try:
            raw = await asyncio.wait_for(proc.stdout.readline(), timeout=wait_limit)
        except TimeoutError:
            yield "chunk", ": keepalive\n\n"
            continue
        if not raw:
            yield "exit", await proc.wait()
            return
        last_activity = time.monotonic()
        line = raw.decode("utf-8", "replace").rstrip("\n")
        if not line:
            continue
        intercepted, sse_chunk = consume_structured_line(line, run.mode, trace)
        if intercepted:
            if sse_chunk:
                yield "chunk", sse_chunk
            continue
        log_lines.append(line)
        # 子进程合并输出里混有 stderr/堆栈原文，只放行已知安全前缀的进度行
        if is_safe_log_line(line):
            yield "chunk", sse_event({"type": "log", "text": line})
