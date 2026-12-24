"""原型运行（PrototypeRun）生命周期状态流转与启动前短事务准备。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.db import engine
from app.core.errors import bad_request, conflict, not_found
from app.core.rls_context import current_tenant_id
from app.models import Prototype, PrototypeRun
from app.models.base import utcnow
from app.prototype import page_renderer
from app.services import (
    ai_config_service,
    prototype_generation_staging,
    prototype_service,
    scope_readiness,
)


def _attach_trace(run: PrototypeRun, trace: dict[str, Any] | None) -> None:
    if not trace:
        return
    plan = dict(run.plan or {})
    plan["executionTrace"] = trace
    run.plan = plan


def require_run(session: Session, prototype: Prototype, run_id: str) -> PrototypeRun:
    run = session.get(PrototypeRun, run_id)
    if run is None or run.prototype_id != prototype.id:
        raise not_found("prototype_run", run_id)
    return run


def require_prototype_for_run(session: Session, tenant_id: str, prototype_id: str) -> Prototype:
    prototype = session.get(Prototype, prototype_id)
    if prototype is None or prototype.tenant_id != tenant_id:
        raise not_found("prototype", prototype_id)
    return prototype


def ensure_no_conflicting_run(session: Session, prototype: Prototype) -> None:
    """并发闸门：原型正在生成或已有执行中的 run 时拒绝再次执行。

    生成期间会清理 staging 并整体替换正式产物目录，并发重入会交错损坏产物。
    """
    running = session.exec(
        select(PrototypeRun)
        .where(
            col(PrototypeRun.prototype_id) == prototype.id,
            col(PrototypeRun.status) == "running",
        )
        .limit(1)
    ).first()
    if running is not None:
        raise conflict(
            "PROTOTYPE_RUN_RUNNING",
            "该原型已有正在执行的生成任务，请等待当前任务完成后再试",
        )
    if prototype.status == "generating":
        raise conflict("PROTOTYPE_GENERATING", "该原型正在生成中，请稍后再试")


def required_agent_ids_for_run(run: PrototypeRun) -> list[str]:
    """按运行模式与已批准页面推导本次需要检查模型可用性的智能体标识。"""
    if run.mode != "generate":
        return ["prototype-agent"]
    pages = [str(item) for item in ((run.plan or {}).get("approvedPages") or []) if str(item)]
    if not pages:
        return ["prototype-agent"]
    ids: list[str] = []
    for pid in pages:
        aid = page_renderer.agent_id_for_channel(pid)
        if aid not in ids:
            ids.append(aid)
    return ids


def ensure_models_available_for_run(run: PrototypeRun) -> tuple[bool, str]:
    for aid in required_agent_ids_for_run(run):
        available, reason = ai_config_service.model_available(agent_id=aid)
        if not available:
            return False, reason
    return True, ""


def start_run(session: Session, prototype: Prototype, run: PrototypeRun) -> None:
    if run.mode == "generate":
        prototype.status = "generating"
        session.add(prototype)
    run.status = "running"
    run.started_at = utcnow()
    run.error = None
    session.add(run)
    # 生成期间必须让其他请求看到 running/generating，否则同 run 可被并发二次执行并损坏产物
    session.commit()


def mark_run_completed(
    session: Session, run: PrototypeRun, *, trace: dict[str, Any] | None = None
) -> None:
    _attach_trace(run, trace)
    run.status = "completed"
    run.finished_at = utcnow()
    session.add(run)
    session.commit()


def mark_run_failed(
    session: Session, run: PrototypeRun, error: str, *, trace: dict[str, Any] | None = None
) -> None:
    _attach_trace(run, trace)
    run.status = "failed"
    run.error = error
    run.finished_at = utcnow()
    session.add(run)
    session.commit()


def fail_run(
    session: Session,
    prototype: Prototype,
    run: PrototypeRun,
    *,
    error: str,
    previous_page_count: int,
    trace: dict[str, Any] | None = None,
) -> None:
    _attach_trace(run, trace)
    if run.mode == "generate":
        prototype.status = "ready" if previous_page_count > 0 else "failed"
        session.add(prototype)
    run.status = "failed"
    run.error = error
    run.finished_at = utcnow()
    session.add(run)
    session.commit()


def _prepare_generate_stage(
    session: Session,
    prototype: Prototype,
    run: PrototypeRun,
    previous_page_count: int,
) -> tuple[Any, list[dict[str, Any]], int]:
    pages = [str(item) for item in ((run.plan or {}).get("approvedPages") or []) if str(item)]
    if not pages:
        fail_run(
            session,
            prototype,
            run,
            error="APPROVED_PAGES_REQUIRED: 生成 run 没有已批准的页面范围",
            previous_page_count=previous_page_count,
        )
        raise bad_request("APPROVED_PAGES_REQUIRED", "生成 run 没有已批准的页面范围，不能启动生成")
    stage = None
    try:
        prototype_service.ensure_pages_unlocked(prototype, pages)
        stage = prototype_service.prepare_generation_staging(prototype, run.id)
        raw_plan = (run.plan or {}).get("pages") or (run.plan or {}).get("planPages")
        plan_pages = (
            [p for p in raw_plan if isinstance(p, dict)] if isinstance(raw_plan, list) else None
        )
        locked_set = {str(x).strip() for x in (prototype.locked_pages or []) if str(x).strip()}
        seeded = prototype_generation_staging.seed_staging_placeholders(
            stage.stage_dir, prototype.name, pages, plan_pages, locked_set
        )
        return stage, seeded, len(pages)
    except Exception as exc:
        if stage is not None:
            prototype_service.cleanup_generation_staging(prototype, stage)
        fail_run(
            session, prototype, run, error=str(exc)[:300], previous_page_count=previous_page_count
        )
        raise


def prepare_execution_session(actor: Actor, prototype_id: str, run_id: str) -> dict[str, Any]:
    """短事务内完成权限、行锁抢占（置 running）与 staging 准备，不把 DB 连接带进 SSE 流。"""
    token = current_tenant_id.set(actor.tenant_id)
    try:
        with Session(engine) as session:
            prototype = session.exec(
                select(Prototype)
                .where(
                    col(Prototype.id) == prototype_id,
                    col(Prototype.tenant_id) == actor.tenant_id,
                )
                .with_for_update()
            ).first()
            if prototype is None:
                raise not_found("prototype", prototype_id)
            prototype_service.require_prototype_access(session, prototype, actor)
            from app.services import project_service

            project_service.ensure_editable(session, prototype.project_id or "", actor.tenant_id)
            run = session.exec(
                select(PrototypeRun)
                .where(
                    col(PrototypeRun.id) == run_id,
                    col(PrototypeRun.prototype_id) == prototype.id,
                )
                .with_for_update()
            ).first()
            if run is None:
                raise not_found("prototype_run", run_id)

            ok_model, reason = ensure_models_available_for_run(run)
            if not ok_model:
                from fastapi import HTTPException, status

                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail={"code": "MODEL_UNAVAILABLE", "message": reason},
                )
            ensure_no_conflicting_run(session, prototype)
            if run.mode in ("generate", "spec") and run.status != "approved":
                raise bad_request("RUN_NOT_APPROVED", "该运行尚未审批，不能生成")
            if run.mode in ("plan", "generate") and prototype.project_id:
                scope_readiness.require_scope_ready(
                    session, actor, prototype.project_id, scene_label="执行页面原型生成"
                )

            previous_page_count = int(prototype.page_count or 0)
            start_run(session, prototype, run)

            stage = None
            seeded_pages: list[dict[str, Any]] = []
            page_count_hint = 1
            if run.mode == "generate":
                stage, seeded_pages, page_count_hint = _prepare_generate_stage(
                    session, prototype, run, previous_page_count
                )

            session.refresh(prototype)
            session.refresh(run)
            from types import SimpleNamespace

            env = prototype_service.agent_env(
                prototype, run_id=run.id if stage is not None else None
            )
            snapshot_proto = SimpleNamespace(
                id=prototype.id,
                tenant_id=prototype.tenant_id,
                project_id=prototype.project_id,
                name=prototype.name,
                locked_pages=list(prototype.locked_pages or []),
            )
            snapshot_run = SimpleNamespace(
                id=run.id,
                prototype_id=run.prototype_id,
                mode=run.mode,
                plan=dict(run.plan or {}),
            )
            return {
                "prototype_id": prototype.id,
                "prototype_name": prototype.name,
                "run_id": run.id,
                "mode": run.mode,
                "plan": dict(run.plan or {}),
                "approved_pages": [
                    str(item) for item in ((run.plan or {}).get("approvedPages") or []) if str(item)
                ],
                "approved_endpoints": [
                    str(item)
                    for item in ((run.plan or {}).get("approvedEndpoints") or [])
                    if str(item)
                ],
                "locked_pages": list(prototype.locked_pages or []),
                "env": env,
                "stage": stage,
                "seeded_pages": seeded_pages,
                "page_count_hint": page_count_hint,
                "previous_page_count": previous_page_count,
                "snapshot_proto": snapshot_proto,
                "snapshot_run": snapshot_run,
            }
    finally:
        current_tenant_id.reset(token)
