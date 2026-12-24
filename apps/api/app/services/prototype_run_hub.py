"""原型生成的后台运行 Hub：脱钩 SSE 连接，支持排队心跳、切走续跑与断线重连事件重放。"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

from app.prototype import paths
from app.services import ai_concurrency, prototype_run_service, prototype_run_stream
from app.services.prototype_run_state import RunStreamState

logger = logging.getLogger(__name__)
_FINISHED_TTL_SECONDS = 180.0

_HUB: dict[str, RunStreamState] = {}


def _prune_finished() -> None:
    now = time.monotonic()
    stale = [
        rid
        for rid, state in _HUB.items()
        if state.finished
        and state.finished_at is not None
        and (now - state.finished_at) > _FINISHED_TTL_SECONDS
    ]
    for rid in stale:
        _HUB.pop(rid, None)


def get_run_state(run_id: str, *, tenant_id: str | None = None) -> RunStreamState | None:
    _prune_finished()
    state = _HUB.get(run_id)
    if state is None:
        return None
    if tenant_id is not None and state.tenant_id != tenant_id:
        return None
    return state


def _exit_events(
    actor: Any,
    ctx: dict[str, Any],
    *,
    code: int,
    log_lines: list[str],
    trace: dict[str, Any],
) -> str:
    mode = ctx["mode"]
    stage = ctx["stage"]
    previous_page_count = ctx["previous_page_count"]
    if code == 0 and (mode != "generate" or stage is not None):
        ok, payload = prototype_run_service.finalize_execution_success(
            actor,
            ctx["prototype_id"],
            ctx["run_id"],
            mode=mode,
            stage=stage,
            approved_pages=ctx["approved_pages"],
            approved_endpoints=ctx["approved_endpoints"],
            previous_page_count=previous_page_count,
            trace=trace,
        )
        if ok:
            data = (
                {**payload, "executionTrace": trace}
                if mode == "generate"
                else {"executionTrace": trace}
            )
            return prototype_run_stream.sse_event(
                {"type": "done", "mode": mode, "code": 0, "data": data}
            )
        return prototype_run_stream.sse_event(
            {
                "type": "error",
                "mode": "generate",
                "code": payload["code"],
                "error": payload["message"],
            }
        ) + prototype_run_stream.sse_event(
            {"type": "done", "mode": "generate", "code": 1, "error": payload["message"]}
        )

    safe_msg = prototype_run_stream.safe_error_message(log_lines, code)
    if mode == "generate" and stage is not None and trace.get("pagesWritten"):
        partial_ok, partial_payload = prototype_run_service.finalize_execution_partial(
            actor,
            ctx["prototype_id"],
            ctx["run_id"],
            stage=stage,
            approved_pages=ctx["approved_pages"],
            approved_endpoints=ctx["approved_endpoints"],
            error=safe_msg,
            trace=trace,
        )
        if partial_ok:
            summary_msg = (
                f"部分页面生成失败（{', '.join(partial_payload['failedPages'][:6])}），"
                f"其余 {partial_payload['pageCount']} 页已保留并可预览：{safe_msg}"
            )
            return prototype_run_stream.sse_event(
                {
                    "type": "error",
                    "mode": mode,
                    "code": "PROTOTYPE_PARTIAL_FAILED",
                    "error": summary_msg,
                    "data": partial_payload,
                }
            ) + prototype_run_stream.sse_event(
                {
                    "type": "done",
                    "mode": mode,
                    "code": 1,
                    "error": summary_msg,
                    "data": {**partial_payload, "executionTrace": trace},
                }
            )

    prototype_run_service.finalize_execution_failure(
        actor,
        ctx["prototype_id"],
        ctx["run_id"],
        stage=stage,
        error=safe_msg,
        previous_page_count=previous_page_count,
        trace=trace,
    )
    return prototype_run_stream.sse_event(
        {
            "type": "error",
            "mode": mode,
            "code": "PROTOTYPE_GENERATION_FAILED",
            "error": safe_msg,
        }
    ) + prototype_run_stream.sse_event(
        {"type": "done", "mode": mode, "code": code, "error": safe_msg}
    )


async def _run_worker(
    state: RunStreamState,
    actor: Any,
    ctx: dict[str, Any],
    timeout_seconds: int,
) -> None:
    mode = ctx["mode"]
    stage = ctx["stage"]
    run_id = ctx["run_id"]
    prototype_id = ctx["prototype_id"]
    previous_page_count = ctx["previous_page_count"]

    state.publish(
        prototype_run_stream.sse_event({"type": "plan", "mode": mode, "data": ctx["plan"]})
    )
    if mode == "generate" and stage is not None:
        state.publish(
            prototype_run_stream.sse_event(
                {"type": "staging_ready", "runId": run_id, "pages": ctx["seeded_pages"]}
            )
        )

    trace = prototype_run_stream.new_trace()
    log_lines: list[str] = []
    started = time.monotonic()
    code = 1
    try:
        is_busy, ahead = ai_concurrency.prototype_slot_pressure()
        if is_busy:
            state.publish(
                prototype_run_stream.sse_event(
                    {
                        "type": "log",
                        "text": (
                            f"[stage] 当前生成并发较高，已加入调度队列（前方约 {ahead} 个任务）…"
                        ),
                    }
                )
            )
        base_concurrency = prototype_run_service.default_page_concurrency()
        async with ai_concurrency.prototype_run_slot(base_concurrency) as (
            waiting_ahead,
            page_conc,
        ):
            if not is_busy and waiting_ahead > 0:
                state.publish(
                    prototype_run_stream.sse_event(
                        {
                            "type": "log",
                            "text": f"[stage] 已加入调度队列（前方 {waiting_ahead} 个任务）…",
                        }
                    )
                )
            started = time.monotonic()
            argv = (
                prototype_run_service.build_agent_argv(ctx["snapshot_proto"], ctx["snapshot_run"])
                if page_conc == base_concurrency
                else prototype_run_service.build_agent_argv(
                    ctx["snapshot_proto"], ctx["snapshot_run"], concurrency=page_conc
                )
            )
            proc = await asyncio.create_subprocess_exec(
                *argv,
                cwd=str(paths.AGENT_CODE_DIR),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=ctx["env"],
            )
            state.proc = proc
            state.publish(prototype_run_stream.sse_event({"type": "start", "mode": mode}))
            run_stub = ctx["snapshot_run"]
            async for kind, value in prototype_run_stream.pump_agent_output(
                proc, run_stub, trace, log_lines, started=started, timeout_seconds=timeout_seconds
            ):
                if kind == "exit":
                    code = value
                else:
                    state.publish(value)
    except asyncio.CancelledError:
        if state.proc is not None and state.proc.returncode is None:
            state.proc.kill()
        trace["durationMs"] = int((time.monotonic() - started) * 1000)
        prototype_run_service.finalize_execution_failure(
            actor,
            prototype_id,
            run_id,
            stage=stage,
            error="已手动终止当前原型生成任务，可重新发起生成",
            previous_page_count=previous_page_count,
            trace=trace,
            only_if_running=True,
        )
        state.publish(
            prototype_run_stream.sse_event(
                {
                    "type": "error",
                    "mode": mode,
                    "code": "PROTOTYPE_CANCELLED",
                    "error": "已停止当前原型生成任务",
                }
            )
            + prototype_run_stream.sse_event(
                {"type": "done", "mode": mode, "code": 1, "error": "已停止当前原型生成任务"}
            )
        )
        state.finish()
        return
    except Exception:  # noqa: BLE001 - spawn/读流异常必须落 run 失败记录
        logger.exception("原型生成子进程异常 prototype=%s run=%s", prototype_id, run_id)
        log_lines.append("[error] 原型生成子进程异常退出，请稍后重试")
    finally:
        if state.proc is not None and state.proc.returncode is None:
            state.proc.kill()

    trace["durationMs"] = int((time.monotonic() - started) * 1000)
    state.publish(_exit_events(actor, ctx, code=code, log_lines=log_lines, trace=trace))
    state.finish()


def start_execution(actor: Any, ctx: dict[str, Any], *, timeout_seconds: int) -> RunStreamState:
    _prune_finished()
    run_id = ctx["run_id"]
    existing = _HUB.get(run_id)
    if existing is not None and not existing.finished:
        return existing
    state = RunStreamState(
        run_id=run_id,
        prototype_id=ctx["prototype_id"],
        tenant_id=actor.tenant_id,
        mode=ctx["mode"],
        loop=asyncio.get_running_loop(),
    )
    _HUB[run_id] = state
    state.task = asyncio.create_task(_run_worker(state, actor, ctx, timeout_seconds))
    return state


async def stream_snapshot_fallback(
    actor: Any, prototype_id: str, run_id: str
) -> AsyncIterator[str]:
    """当内存 hub 无活跃状态时的兜底事件流：重放终态或轻量轮询直到结束。"""
    snap = await asyncio.to_thread(
        prototype_run_service.check_run_snapshot, actor, prototype_id, run_id
    )
    plan = snap.get("plan") or {}
    yield prototype_run_stream.sse_event({"type": "plan", "mode": snap["mode"], "data": plan})
    while snap["status"] == "running":
        yield ": keepalive\n\n"
        await asyncio.sleep(2.5)
        snap = await asyncio.to_thread(
            prototype_run_service.check_run_snapshot, actor, prototype_id, run_id
        )
    trace = snap.get("executionTrace")
    if snap["status"] == "completed":
        yield prototype_run_stream.sse_event(
            {
                "type": "done",
                "mode": snap["mode"],
                "code": 0,
                "data": {"pageCount": snap["pageCount"], "executionTrace": trace},
            }
        )
        return
    err_msg = snap.get("error") or "原型生成未完成，请重试"
    failed_pages = (snap.get("plan") or {}).get("failedPages") or []
    yield prototype_run_stream.sse_event(
        {
            "type": "error",
            "mode": snap["mode"],
            "code": "PROTOTYPE_PARTIAL_FAILED" if failed_pages else "PROTOTYPE_GENERATION_FAILED",
            "error": err_msg,
            "data": {"failedPages": failed_pages, "pageCount": snap["pageCount"]},
        }
    ) + prototype_run_stream.sse_event(
        {
            "type": "done",
            "mode": snap["mode"],
            "code": 1,
            "error": err_msg,
            "data": {"failedPages": failed_pages, "executionTrace": trace},
        }
    )


async def stream_state(state: RunStreamState) -> AsyncIterator[str]:
    """订阅某个运行的实时 SSE 事件；客户端断开只退订本身，不杀后台生成任务。"""
    history, queue = state.snapshot_and_subscribe()
    try:
        for chunk in history:
            yield chunk
        if queue is None:
            return
        while True:
            try:
                item = await asyncio.wait_for(
                    queue.get(), timeout=prototype_run_stream.KEEPALIVE_SECONDS
                )
            except TimeoutError:
                yield ": keepalive\n\n"
                continue
            if item is None:
                return
            yield item
    finally:
        if queue is not None:
            state.subscribers.discard(queue)


def _abort_state_on_loop(state: RunStreamState) -> None:
    if state.proc is not None and state.proc.returncode is None:
        state.proc.kill()
    if state.task is not None and not state.task.done():
        state.task.cancel()


def cancel(run_id: str) -> bool:
    state = _HUB.get(run_id)
    if state is None:
        return False
    state.cancelled = True
    try:
        running_loop = asyncio.get_running_loop()
    except RuntimeError:
        running_loop = None
    if state.loop is not None and state.loop is not running_loop and not state.loop.is_closed():
        state.loop.call_soon_threadsafe(_abort_state_on_loop, state)
    else:
        _abort_state_on_loop(state)
    return True
