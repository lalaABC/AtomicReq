"""原型运行（PrototypeRun）生命周期、执行轨迹持久化与 Agent 命令行组装。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.db import engine
from app.core.errors import bad_request
from app.core.rls_context import bind_tenant, current_tenant_id
from app.models import Prototype, PrototypeRun, Tenant
from app.models.base import utcnow
from app.prototype.core import endpoints as endpoint_core
from app.services import (
    audit_service,
    prototype_package_service,
    prototype_service,
    scope_readiness,
)
from app.services.common import canonical_hash
from app.services.prototype_agent_command import (
    _skills_for_endpoints as _skills_for_endpoints,
)
from app.services.prototype_agent_command import (
    build_agent_argv as build_agent_argv,
)
from app.services.prototype_agent_command import (
    default_page_concurrency as default_page_concurrency,
)
from app.services.prototype_agent_command import (
    generation_timeout_seconds as generation_timeout_seconds,
)
from app.services.prototype_run_finalize import (
    check_run_snapshot as check_run_snapshot,
)
from app.services.prototype_run_finalize import (
    complete_generation as complete_generation,
)
from app.services.prototype_run_finalize import (
    finalize_execution_partial as finalize_execution_partial,
)
from app.services.prototype_run_finalize import (
    finalize_execution_success as finalize_execution_success,
)
from app.services.prototype_run_finalize import (
    run_trace_json as run_trace_json,
)
from app.services.prototype_run_lifecycle import (
    ensure_models_available_for_run as ensure_models_available_for_run,
)
from app.services.prototype_run_lifecycle import (
    ensure_no_conflicting_run as ensure_no_conflicting_run,
)
from app.services.prototype_run_lifecycle import (
    fail_run,
)
from app.services.prototype_run_lifecycle import (
    mark_run_completed as mark_run_completed,
)
from app.services.prototype_run_lifecycle import (
    mark_run_failed as mark_run_failed,
)
from app.services.prototype_run_lifecycle import (
    prepare_execution_session as prepare_execution_session,
)
from app.services.prototype_run_lifecycle import (
    require_prototype_for_run as require_prototype_for_run,
)
from app.services.prototype_run_lifecycle import (
    require_run as require_run,
)
from app.services.prototype_run_lifecycle import (
    required_agent_ids_for_run as required_agent_ids_for_run,
)
from app.services.prototype_run_lifecycle import (
    start_run as start_run,
)


def find_prototype(session: Session, prototype_id: str) -> Prototype | None:
    return session.get(Prototype, prototype_id)


def refresh_prototype(session: Session, prototype: Prototype) -> None:
    session.refresh(prototype)


def create_run(session: Session, actor: Actor, prototype: Prototype, payload: Any) -> PrototypeRun:
    if payload.mode in ("plan", "generate") and prototype.project_id:
        scope_readiness.require_scope_ready(
            session, actor, prototype.project_id, scene_label="规划或生成页面原型"
        )
    plan: dict[str, Any] = {}
    if payload.mode in ("plan", "generate"):
        plan = endpoint_core.detect_endpoints(payload.prompt or "", [])
        plan["prompt"] = payload.prompt or ""
        if payload.mode == "generate":
            plan["packageContext"] = prototype_package_service.build_compact_context(
                session, prototype.project_id, prototype.tenant_id
            )
    elif payload.mode == "spec":
        plan = {"spec": payload.spec or ""}
    run = PrototypeRun(
        tenant_id=prototype.tenant_id,
        prototype_id=prototype.id,
        mode=payload.mode,
        status="proposed" if plan else "pending",
        plan=plan,
        plan_hash=canonical_hash(plan) if plan else None,
        created_by=actor.id,
    )
    session.add(run)
    audit_service.record(
        session,
        actor,
        object_type="prototype_run",
        object_id=run.id,
        action="created",
        after={"prototypeId": prototype.id, "mode": payload.mode},
    )
    session.commit()
    session.refresh(run)
    return run


def approve_run(session: Session, actor: Actor, run: PrototypeRun, payload: Any) -> PrototypeRun:
    plan = dict(run.plan or {})
    if payload.pages is not None:
        plan["approvedPages"] = [str(p).strip() for p in payload.pages if str(p).strip()]
    if payload.endpoints is not None:
        try:
            plan["approvedEndpoints"] = endpoint_core.normalize_endpoints(
                payload.endpoints, strict=True
            )
        except ValueError as exc:
            raise bad_request("INVALID_ENDPOINT", str(exc)) from exc
    run.plan = plan
    run.plan_hash = canonical_hash(plan)
    run.status = "approved"
    run.approved_by = actor.id
    run.approved_at = utcnow()
    audit_service.record(
        session,
        actor,
        object_type="prototype_run",
        object_id=run.id,
        action="approved",
        after={"planHash": run.plan_hash, "endpoints": plan.get("approvedEndpoints") or []},
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def list_runs(session: Session, prototype: Prototype, *, limit: int = 20) -> list[PrototypeRun]:
    return list(
        session.exec(
            select(PrototypeRun)
            .where(PrototypeRun.prototype_id == prototype.id)
            .order_by(col(PrototypeRun.created_at).desc())
            .limit(limit)
        ).all()
    )


def finalize_execution_failure(
    actor: Actor,
    prototype_id: str,
    run_id: str,
    *,
    stage: Any,
    error: str,
    previous_page_count: int,
    trace: dict[str, Any],
    only_if_running: bool = False,
) -> None:
    """短事务回写失败或断连收尾状态。"""
    token = current_tenant_id.set(actor.tenant_id)
    try:
        with Session(engine) as session:
            prototype = session.get(Prototype, prototype_id)
            run = session.get(PrototypeRun, run_id)
            if prototype is None or run is None:
                return
            if only_if_running and run.status != "running":
                return
            if stage is not None:
                prototype_service.cleanup_generation_staging(prototype, stage)
            fail_run(
                session,
                prototype,
                run,
                error=error,
                previous_page_count=previous_page_count,
                trace=trace,
            )
    finally:
        current_tenant_id.reset(token)


def _restore_prototype_status(prototype: Prototype) -> str:
    return "ready" if int(prototype.page_count or 0) > 0 else "failed"


def cancel_running_runs(
    session: Session,
    prototype: Prototype,
    run_id: str | None = None,
    *,
    reason: str = "已手动终止当前原型生成任务，可重新发起生成",
) -> list[str]:
    """终止卡住或进行中的原型生成任务，并恢复原型状态。"""
    stmt = select(PrototypeRun).where(
        col(PrototypeRun.prototype_id) == prototype.id,
        col(PrototypeRun.status) == "running",
    )
    if run_id:
        stmt = stmt.where(col(PrototypeRun.id) == run_id)
    running_rows = session.exec(stmt).all()
    cancelled_ids: list[str] = []
    for row in running_rows:
        row.status = "failed"
        row.error = reason
        row.finished_at = utcnow()
        session.add(row)
        cancelled_ids.append(row.id)
    if prototype.status == "generating" or any(r.mode == "generate" for r in running_rows):
        prototype.status = _restore_prototype_status(prototype)
        session.add(prototype)
    if cancelled_ids or prototype.status in ("ready", "failed"):
        session.commit()
    return cancelled_ids


def recover_interrupted_runs(session: Session) -> int:
    """服务启动时将上次进程中断遗留的 running 原型任务标记为失败，避免永久锁死。"""
    tenant_ids = session.exec(select(col(Tenant.id))).all()
    recovered = 0
    for tenant_id in tenant_ids:
        bind_tenant(session, tenant_id)
        running_rows = session.exec(
            select(PrototypeRun).where(
                col(PrototypeRun.tenant_id) == tenant_id,
                col(PrototypeRun.status) == "running",
            )
        ).all()
        generating_protos = session.exec(
            select(Prototype).where(
                col(Prototype.tenant_id) == tenant_id,
                col(Prototype.status) == "generating",
            )
        ).all()
        if not running_rows and not generating_protos:
            session.rollback()
            continue
        proto_by_id = {p.id: p for p in generating_protos}
        for row in running_rows:
            row.status = "failed"
            row.error = "后台服务已重启，上次原型生成已中断，请重新生成。"
            row.finished_at = utcnow()
            session.add(row)
            if row.mode == "generate" and row.prototype_id not in proto_by_id:
                proto = session.get(Prototype, row.prototype_id)
                if proto is not None:
                    proto_by_id[proto.id] = proto
        for proto in proto_by_id.values():
            if proto.status == "generating":
                proto.status = _restore_prototype_status(proto)
                session.add(proto)
        session.commit()
        recovered += max(len(running_rows), len(generating_protos))
    return recovered
