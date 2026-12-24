"""原型运行 API：创建、审批、查询历史轨迹、后台运行 Hub 接入与 SSE 订阅。

session 读写全部集中在 services 层；本模块只做参数校验、模型可用性闸门与 SSE 编排。
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from app.api.deps import SessionDep
from app.api.routes.prototypes import _require
from app.core.actor import ActorDep, ShortSessionActorDep
from app.models import PrototypeRun
from app.schemas.prototype import RunApprove, RunCreate
from app.services import (
    ai_config_service,
    project_service,
    prototype_run_hub,
    prototype_run_service,
)

router = APIRouter(prefix="/prototypes", tags=["prototypes"])


def _ensure_model_available() -> None:
    available, reason = ai_config_service.model_available(agent_id="prototype-agent")
    if not available:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "MODEL_UNAVAILABLE", "message": reason},
        )


def _run_dict(run: PrototypeRun) -> dict[str, Any]:
    plan = run.plan or {}
    return {
        "id": run.id,
        "prototypeId": run.prototype_id,
        "mode": run.mode,
        "status": run.status,
        "plan": plan,
        "planHash": run.plan_hash,
        "executionTrace": plan.get("executionTrace"),
        "approvedBy": run.approved_by,
        "approvedAt": run.approved_at.isoformat() if run.approved_at else None,
        "error": run.error,
        "startedAt": run.started_at.isoformat() if run.started_at else None,
        "finishedAt": run.finished_at.isoformat() if run.finished_at else None,
        "createdAt": run.created_at.isoformat() if run.created_at else None,
    }


@router.get("/{prototype_id}/runs")
def list_runs(
    prototype_id: str,
    session: SessionDep,
    actor: ActorDep,
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    prototype = _require(session, actor, prototype_id)
    rows = prototype_run_service.list_runs(session, prototype, limit=limit)
    return {"items": [_run_dict(row) for row in rows]}


@router.post("/{prototype_id}/runs")
def create_run(prototype_id: str, payload: RunCreate, session: SessionDep, actor: ActorDep) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    _ensure_model_available()
    run = prototype_run_service.create_run(session, actor, prototype, payload)
    return _run_dict(run)


@router.post("/{prototype_id}/runs/{run_id}/approve")
def approve_run(
    prototype_id: str, run_id: str, payload: RunApprove, session: SessionDep, actor: ActorDep
) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    run = prototype_run_service.require_run(session, prototype, run_id)
    run = prototype_run_service.approve_run(session, actor, run, payload)
    return _run_dict(run)


@router.get("/{prototype_id}/runs/{run_id}")
def get_run(prototype_id: str, run_id: str, session: SessionDep, actor: ActorDep) -> dict:
    prototype = _require(session, actor, prototype_id)
    return _run_dict(prototype_run_service.require_run(session, prototype, run_id))


@router.post("/{prototype_id}/runs/{run_id}/cancel")
def cancel_run(prototype_id: str, run_id: str, session: SessionDep, actor: ActorDep) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    target_id = None if run_id == "active" else run_id
    cancelled_ids = prototype_run_service.cancel_running_runs(session, prototype, target_id)
    for cid in cancelled_ids:
        prototype_run_hub.cancel(cid)
    return {
        "cancelled": bool(cancelled_ids) or prototype.status != "generating",
        "cancelledRunIds": cancelled_ids,
        "prototypeStatus": prototype.status,
    }


@router.post("/{prototype_id}/runs/{run_id}/execute")
async def execute_run(
    prototype_id: str, run_id: str, actor: ShortSessionActorDep
) -> StreamingResponse:
    """短事务抢占即还 DB 连接；后台独立执行并通过事件 Hub 推流（断连不杀任务）。"""
    ctx = await asyncio.to_thread(
        prototype_run_service.prepare_execution_session, actor, prototype_id, run_id
    )
    timeout_seconds = prototype_run_service.generation_timeout_seconds(ctx["page_count_hint"])
    state = prototype_run_hub.start_execution(actor, ctx, timeout_seconds=timeout_seconds)
    return StreamingResponse(
        prototype_run_hub.stream_state(state),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{prototype_id}/runs/{run_id}/events")
async def subscribe_run_events(
    prototype_id: str, run_id: str, actor: ShortSessionActorDep
) -> StreamingResponse:
    """断线重连或切回页面后订阅运行期事件流（重放历史事件并继续接收实时进度）。"""
    state = prototype_run_hub.get_run_state(run_id, tenant_id=actor.tenant_id)
    if state is not None and state.prototype_id == prototype_id:
        await asyncio.to_thread(
            prototype_run_service.check_run_snapshot, actor, prototype_id, run_id
        )
        stream = prototype_run_hub.stream_state(state)
    else:
        stream = prototype_run_hub.stream_snapshot_fallback(actor, prototype_id, run_id)
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
