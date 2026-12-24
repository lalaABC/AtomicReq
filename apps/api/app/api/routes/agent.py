from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from app.api.deps import SessionDep
from app.core.actor import ActorDep, ShortSessionActorDep
from app.core.db import engine
from app.core.errors import bad_request
from app.core.rls_context import current_tenant_id
from app.models.base import new_id
from app.schemas.capability import (
    AssemblyChatRequest,
    AssemblyReviewRequest,
    AssemblyRunCreate,
)
from app.services import (
    agent_assembly_runs,
    agent_assembly_service,
    ai_requirement_service,
    capability_proposals,
)
from app.services.agent_assembly_proposal import create_run_and_propose
from app.services.agent_assembly_runs import get_run, list_runs, question_summary

router = APIRouter(prefix="/agent", tags=["agent"])
logger = logging.getLogger(__name__)


def _parse_config(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise bad_request("INVALID_CONFIG_JSON", "config must be valid JSON") from exc
    if not isinstance(parsed, dict):
        raise bad_request("INVALID_CONFIG_JSON", "config must be a JSON object")
    return parsed


@router.get("/capabilities/search")
def search_capabilities(
    session: SessionDep,
    actor: ActorDep,
    module: str | None = None,
    action: str | None = None,
    object_value: str | None = Query(default=None, alias="object"),
    terminal: str | None = None,
    role: str | None = None,
    config: str | None = None,
    limit: int = Query(default=10, ge=1, le=50),
):
    return capability_proposals.search_capabilities(
        session,
        actor.tenant_id,
        module=module,
        action=action,
        object_value=object_value,
        terminal=terminal,
        role=role,
        config=_parse_config(config),
        limit=limit,
    )


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/chat")
def create_chat_run(payload: AssemblyChatRequest, session: SessionDep, actor: ActorDep):
    return ai_requirement_service.create_chat_run(session, actor, payload)


def _format_stream_event(event: dict[str, Any]) -> str | None:
    event_type = event.get("type")
    if event_type == "delta":
        return _sse({"type": "delta", "text": event.get("text") or ""})
    if event_type == "thinking":
        return _sse({"type": "thinking", "chars": int(event.get("chars") or 0)})
    if event_type == "tool_call":
        return _sse(event)
    if event_type == "questions_ready":
        return _sse(
            {
                "type": "questions_ready",
                "questions": event.get("questions") or [],
            }
        )
    if event_type == "error":
        return _sse({"type": "error", "error": event.get("error") or "模型调用失败"})
    return None


@router.post("/chat/stream")
def stream_chat_run(
    payload: AssemblyChatRequest,
    actor: ShortSessionActorDep,
) -> StreamingResponse:
    # 校验和取数用独立短事务，出块前就释放；否则流式落库会等自己持有的项目行锁
    current_tenant_id.set(actor.tenant_id)
    with Session(engine) as prep_session:
        agent_payload = ai_requirement_service.prepare_chat_stream(prep_session, actor, payload)

    def event_stream() -> Iterator[str]:
        # 流开始先下发本轮预生成的 run id，前端在流式期间据此去重，
        # 避免把上一轮已落库的回复误判为本轮实时气泡而隐藏。
        # 约定：本事件只是流式期间的提示。若 idempotency_key 命中已有 run，
        # create_chat_run 会直接返回那条已有 run（id 与这里预生成的不同），
        # 此时 done 事件里的 run.id 才是权威值，前端必须以 done 覆盖本提示。
        preset_run_id = new_id("arun")
        yield _sse({"type": "run", "run_id": preset_run_id})
        result: dict[str, Any] | None = None
        # 只读工具由模型会话在每次调用时自行开短 Session，并显式绑定
        # 当前请求的 actor；流式生成器不长期持有池连接与事务。
        try:
            for event in ai_requirement_service.iter_chat_stream_events(agent_payload, None, actor):
                if event.get("type") == "result":
                    result = event.get("result")
                    continue
                chunk = _format_stream_event(event)
                if chunk is not None:
                    yield chunk
                if event.get("type") == "error":
                    return
        except Exception:
            logger.exception("需求装配流式会话异常中断")
            yield _sse({"type": "error", "error": "模型会话异常中断，请稍后重试"})
            return
        if not result:
            yield _sse({"type": "error", "error": "模型没有返回可用结果"})
            return
        try:
            current_tenant_id.set(actor.tenant_id)
            with Session(engine) as persist_session:
                run = ai_requirement_service.create_chat_run(
                    persist_session,
                    actor,
                    payload,
                    preset_result=result,
                    preset_run_id=preset_run_id,
                )
        except Exception as exc:  # 流已开始，错误只能走事件
            detail = getattr(exc, "detail", None) or str(exc)
            yield _sse({"type": "error", "error": str(detail)})
            return
        yield _sse({"type": "done", "run": run})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/runs")
def create_assembly_run(payload: AssemblyRunCreate, session: SessionDep, actor: ActorDep):
    return create_run_and_propose(session, actor, payload)


@router.get("/runs")
def list_assembly_runs(
    session: SessionDep,
    actor: ActorDep,
    project_id: str | None = None,
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    return list_runs(
        session,
        actor,
        project_id=project_id,
        status=status,
        limit=limit,
        offset=offset,
    )


@router.get("/runs/{run_id}")
def get_assembly_run(run_id: str, session: SessionDep, actor: ActorDep):
    return get_run(session, actor, run_id)


@router.get("/runs/{run_id}/candidates")
def list_run_candidates(run_id: str, session: SessionDep, actor: ActorDep):
    return agent_assembly_runs.list_run_candidates(session, actor, run_id)


@router.get("/candidates/{candidate_id}")
def get_candidate(candidate_id: str, session: SessionDep, actor: ActorDep):
    return agent_assembly_runs.get_candidate(session, actor, candidate_id)


@router.post("/candidates/{candidate_id}/review")
def review_candidate(
    candidate_id: str,
    payload: AssemblyReviewRequest,
    session: SessionDep,
    actor: ActorDep,
):
    return agent_assembly_service.review_candidate(session, actor, candidate_id, payload)


@router.get("/questions/summary")
def questions_summary(session: SessionDep, actor: ActorDep):
    return question_summary(session, actor)


@router.get("/review-queue")
def review_queue(
    session: SessionDep,
    actor: ActorDep,
    limit: int = Query(default=50, ge=1, le=200),
    project_id: str | None = Query(default=None),
):
    return agent_assembly_runs.review_queue(session, actor, limit=limit, project_id=project_id)
