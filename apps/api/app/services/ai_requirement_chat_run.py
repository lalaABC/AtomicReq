"""AI 系统级需求装配的单轮运行辅助：受控只读工具与双向 NDJSON 流。

- tool_execution_context：声明本轮模型会话里只读工具可用的 Session 与 actor；
- _ToolChannel：响应 Node 的 tool_request，单会话最多 MAX_TOOL_ROUNDS 次；
- stream_output_events / iter_stream_events：首行写 init，转发 delta，
  回落 tool_response，并在 stdout 每条记录上重置空闲看门狗；
- invoke_agent：同步路径复用同一进程交互与工具调度。

工具默认在每次调用时新开短 Session 并显式绑定租户上下文，避免长连接与
事务残留；显式传入 Session 的调用方（同步路径、单测）沿用该 Session。
所有 SQL 异常只在服务端记日志，回给模型统一脱敏文案。
"""

from __future__ import annotations

import hashlib
import json
import logging
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from app.core.actor import Actor
from app.core.db import engine
from app.core.rls_context import current_tenant_id
from app.services import ai_prompt_store, ai_requirement_tools
from app.services.ai_requirement_process import (
    IdleWatchdog,
    StderrTail,
    close_process,
    log_stderr_if_any,
    spawn_agent,
    write_json_line,
)
from app.services.ai_requirement_reply import classify_node_model_error, describe_tool_call

__all__ = [
    "MAX_TOOL_ROUNDS",
    "iter_stream_events",
    "invoke_agent",
    "requirement_prompt_version",
    "spawn_agent",
    "tool_execution_context",
]

logger = logging.getLogger(__name__)

# 单次会话最多允许的只读工具调用次数，防止死循环。
MAX_TOOL_ROUNDS = 8
STREAM_IDLE_SECONDS = 240.0
SYNC_IDLE_SECONDS = 120.0


class ToolQueryUnavailable(RuntimeError):
    """数据库查询失败时的对外文案；原始异常只进服务端日志。"""


NODE_MODEL_ERROR_MESSAGE = "模型调用失败"


def _client_model_error(raw: Any) -> str:
    """Node 子进程的 error 记录原文只进服务端日志，对外只暴露可归类的安全中文。"""
    message = str(raw or "").strip()
    if message:
        logger.warning("需求装配 Node 会话原始错误（仅日志）：%s", message)
    return classify_node_model_error(message, NODE_MODEL_ERROR_MESSAGE)


# 工具执行上下文：当前请求的 Session + actor（RLS 租户随 Session 事务绑定）。
_tool_session: ContextVar[Any | None] = ContextVar("assembly_tool_session", default=None)
_tool_actor: ContextVar[Actor | None] = ContextVar("assembly_tool_actor", default=None)


@contextmanager
def tool_execution_context(session: Any, actor: Actor) -> Iterator[None]:
    """声明本段模型会话里只读工具可用的 Session 与 actor。"""
    token_session = _tool_session.set(session)
    token_actor = _tool_actor.set(actor)
    try:
        yield
    finally:
        _tool_session.reset(token_session)
        _tool_actor.reset(token_actor)


def requirement_prompt_version() -> str:
    """需求装配提示词版本：已发布提示词内容的 8 位短哈希，发布新版本即换版本。"""
    content = ai_prompt_store.published_text("requirement")
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:8]


def _execute_tool(
    session: Session, actor: Actor, project_id: str, name: str, args: dict[str, Any]
) -> dict[str, Any]:
    try:
        return ai_requirement_tools.execute_tool(session, actor, project_id, name, args)
    except SQLAlchemyError:
        session.rollback()
        logger.exception("需求装配只读工具查询失败：%s", name)
        raise ToolQueryUnavailable("查询暂时不可用，请稍后重试") from None


def _execute_in_short_session(
    actor: Actor, project_id: str, name: str, args: dict[str, Any]
) -> dict[str, Any]:
    token = current_tenant_id.set(actor.tenant_id)
    try:
        with Session(engine) as session:
            return _execute_tool(session, actor, project_id, name, args)
    finally:
        current_tenant_id.reset(token)


def _make_responder(
    project_id: str, session: Any | None = None, actor: Actor | None = None
) -> Callable[[str, dict[str, Any]], dict[str, Any]]:
    """构造工具执行函数：显式 Session 优先；否则按请求 actor 开短 Session。"""

    def responder(name: str, args: dict[str, Any]) -> dict[str, Any]:
        bound_session = session if session is not None else _tool_session.get()
        bound_actor = actor if actor is not None else _tool_actor.get()
        if bound_actor is None:
            raise ValueError("当前会话无数据库上下文，不能执行只读工具")
        if bound_session is not None:
            return _execute_tool(bound_session, bound_actor, project_id, name, args)
        return _execute_in_short_session(bound_actor, project_id, name, args)

    return responder


class _ToolChannel:
    """在当前 Session + actor 下响应 Node 的只读工具请求，并记录调用次数。"""

    def __init__(
        self,
        responder: Callable[[str, dict[str, Any]], dict[str, Any]],
        project_id: str,
    ) -> None:
        self.responder = responder
        self.project_id = project_id
        self.rounds = 0
        self.records: list[dict[str, str]] = []

    def handle(self, proc: subprocess.Popen[str], request: dict[str, Any]) -> dict[str, str]:
        req_id = str(request.get("id") or "")
        name = str(request.get("name") or "")
        raw_args = request.get("args")
        args: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}
        label, target = describe_tool_call(name, args)
        started = time.monotonic()
        self.rounds += 1
        ok = False
        try:
            if self.rounds > MAX_TOOL_ROUNDS:
                raise ValueError(f"单轮会话最多允许 {MAX_TOOL_ROUNDS} 次只读工具调用")
            data = self.responder(name, args)
            response = {"type": "tool_response", "id": req_id, "ok": True, "data": data}
            ok = True
        except SQLAlchemyError:
            logger.exception("需求装配只读工具连接或事务失败：%s", name)
            response = {
                "type": "tool_response",
                "id": req_id,
                "ok": False,
                "error": "查询暂时不可用，请稍后重试",
            }
        except (ValueError, KeyError, TypeError, RuntimeError) as exc:
            # 工具失败回传错误给模型，不中断本轮会话。
            response = {
                "type": "tool_response",
                "id": req_id,
                "ok": False,
                "error": str(exc) or "工具执行失败",
            }
        write_json_line(proc, response)
        elapsed_ms = max(1, int((time.monotonic() - started) * 1000))
        entry = {
            "id": req_id or f"tool-{self.rounds}",
            "name": label,
            "target": target,
            "status": "complete" if ok else "error",
            "duration": f"{elapsed_ms}ms",
        }
        self.records.append(entry)
        return entry


def _decoded_records(proc: subprocess.Popen[str]) -> Iterator[dict[str, Any]]:
    for raw in proc.stdout or ():
        line = raw.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            yield record


def _record_event(
    record: dict[str, Any],
    proc: subprocess.Popen[str],
    channel: _ToolChannel | None,
    result_holder: list[dict[str, Any]],
    visible_holder: list[str] | None,
) -> dict[str, str] | None:
    """把一条 Node 记录翻译成要转发的事件；工具请求在此就地回落。"""
    event_type = record.get("type")
    if event_type == "tool_request":
        if channel is not None:
            channel.handle(proc, record)
        return None
    if event_type == "thinking":
        chars = int(record.get("chars") or 0)
        return {"type": "thinking", "chars": str(max(0, chars))}
    if event_type == "delta":
        text = str(record.get("text") or "")
        if not text:
            return None
        if visible_holder is not None:
            visible_holder.append(text)
        return {"type": "delta", "text": text}
    if event_type == "done":
        result_holder.clear()
        result = record.get("result")
        if isinstance(result, dict):
            result_holder.append(result)
        return None
    if event_type == "error":
        return {"type": "error", "error": _client_model_error(record.get("error"))}
    return None


def stream_output_events(
    proc: subprocess.Popen[str],
    agent_payload: dict[str, Any],
    result_holder: list[dict[str, Any]],
    channel: _ToolChannel | None = None,
    visible_holder: list[str] | None = None,
    watchdog: IdleWatchdog | None = None,
) -> Iterator[dict[str, str]]:
    """写首行 init 并以双向 NDJSON 驱动：转发 delta，回落 tool_response，
    done 的 result 写入 result_holder。收到 error 事件时提前结束。
    """
    write_json_line(proc, {"type": "init", "payload": agent_payload})
    for record in _decoded_records(proc):
        if watchdog is not None:
            watchdog.touch()
        if record.get("type") == "tool_request":
            if channel is not None:
                raw_args = record.get("args")
                label, target = describe_tool_call(
                    str(record.get("name") or ""), raw_args if isinstance(raw_args, dict) else {}
                )
                req_id = str(record.get("id") or f"tool-{channel.rounds + 1}")
                yield {
                    "type": "tool_call",
                    "id": req_id,
                    "name": label,
                    "target": target,
                    "status": "running",
                }
                done_entry = channel.handle(proc, record)
                yield {"type": "tool_call", **done_entry}
            continue
        event = _record_event(record, proc, channel, result_holder, visible_holder)
        if record.get("type") == "done":
            # done 是会话的终态：立即收尾并结束进程，避免等一个可能不退出
            # 的 Node 进程把请求挂死。
            return
        if event is None:
            continue
        yield event
        if event["type"] == "error":
            return
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def _stream_result_error(watchdog: IdleWatchdog, stderr: StderrTail) -> dict[str, str]:
    if watchdog.fired:
        return {
            "type": "error",
            "error": log_stderr_if_any(f"模型响应超时（{int(watchdog.seconds)} 秒无输出）", stderr),
        }
    return {
        "type": "error",
        "error": log_stderr_if_any("模型没有返回可用结果，请稍后重试", stderr),
    }


def iter_stream_events(
    agent_payload: dict[str, Any], session: Any | None = None, actor: Actor | None = None
) -> Iterator[dict[str, Any]]:
    """启动 Pi 双向会话，把 NDJSON 事件流翻译成 delta / result / error。

    看门狗按 stdout 活动重置；模型或 CLI 卡住时主动结束进程，避免流永久挂起。
    """
    proc_or_error = spawn_agent()
    if isinstance(proc_or_error, dict):
        yield proc_or_error
        return
    proc = proc_or_error
    stderr = StderrTail()
    stderr.start(proc.stderr)
    project_id = str((agent_payload.get("project") or {}).get("id") or "")
    channel = _ToolChannel(_make_responder(project_id, session, actor), project_id)
    result_holder: list[dict[str, Any]] = []
    visible_holder: list[str] = []
    watchdog = IdleWatchdog(proc, STREAM_IDLE_SECONDS)
    errored = False
    try:
        for event in stream_output_events(
            proc, agent_payload, result_holder, channel, visible_holder, watchdog
        ):
            if event["type"] == "error":
                errored = True
            yield event
    finally:
        watchdog.cancel()
        close_process(proc)
    if errored:
        return
    result = result_holder[-1] if result_holder else None
    if not result or not result.get("ok"):
        yield _stream_result_error(watchdog, stderr)
        return
    _reconcile_reply(result, "".join(visible_holder))
    if channel.records:
        result["tool_calls"] = list(channel.records)
    yield {"type": "result", "result": result}


def _reconcile_reply(result: dict[str, Any], visible_text: str) -> None:
    """落库正文取用户实际看到的流式文本，避免收尾小结只出现在流式里。

    流式已推送正文时以可见文本为准；否则回退到 submit 工具里的 reply 兜底。
    """
    if not visible_text.strip():
        return
    data = result.get("data")
    if isinstance(data, dict):
        data["reply"] = visible_text


def invoke_agent(agent_payload: dict[str, Any]) -> dict[str, Any]:
    """同步路径：复用同一双向进程交互与工具调度，返回模型结果 dict。"""
    proc_or_error = spawn_agent()
    if isinstance(proc_or_error, dict):
        raise RuntimeError(str(proc_or_error.get("error") or "无法启动 Pi 会话"))
    proc = proc_or_error
    stderr = StderrTail()
    stderr.start(proc.stderr)
    project_id = str((agent_payload.get("project") or {}).get("id") or "")
    channel = _ToolChannel(_make_responder(project_id), project_id)
    result_holder: list[dict[str, Any]] = []
    visible_holder: list[str] = []
    watchdog = IdleWatchdog(proc, SYNC_IDLE_SECONDS)
    error: str | None = None
    try:
        for event in stream_output_events(
            proc, agent_payload, result_holder, channel, visible_holder, watchdog
        ):
            if event["type"] == "error":
                error = str(event.get("error") or "模型调用失败")
                break
    finally:
        watchdog.cancel()
        close_process(proc)
    if error:
        raise RuntimeError(error)
    result = result_holder[-1] if result_holder else None
    if not result or not result.get("ok"):
        if watchdog.fired:
            raise RuntimeError(
                log_stderr_if_any(f"模型响应超时（{int(watchdog.seconds)} 秒无输出）", stderr)
            )
        raise RuntimeError(log_stderr_if_any("模型没有返回可用结果，请稍后重试", stderr))
    _reconcile_reply(result, "".join(visible_holder))
    return result
