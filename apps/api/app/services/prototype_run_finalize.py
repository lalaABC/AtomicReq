"""原型运行（PrototypeRun）收尾回写、执行轨迹快照与完成态审计。"""

from __future__ import annotations

import json
from typing import Any

from sqlmodel import Session

from app.core.actor import Actor
from app.core.db import engine
from app.core.rls_context import current_tenant_id
from app.models import Prototype, PrototypeRun
from app.models.base import utcnow
from app.services import audit_service, prototype_service
from app.services.prototype_run_lifecycle import (
    _attach_trace,
    fail_run,
    mark_run_completed,
    require_prototype_for_run,
    require_run,
)


def finalize_execution_success(
    actor: Actor,
    prototype_id: str,
    run_id: str,
    *,
    mode: str,
    stage: Any,
    approved_pages: list[str],
    approved_endpoints: list[str],
    previous_page_count: int,
    trace: dict[str, Any],
) -> tuple[bool, dict[str, Any]]:
    """流式结束后在短事务内校验 staging、提升正式产物并更新运行完成态。"""
    token = current_tenant_id.set(actor.tenant_id)
    try:
        with Session(engine) as session:
            prototype = require_prototype_for_run(session, actor.tenant_id, prototype_id)
            run = require_run(session, prototype, run_id)
            if mode != "generate" or stage is None:
                mark_run_completed(session, run, trace=trace)
                return True, {"pageCount": int(prototype.page_count or 0), "pages": []}
            try:
                routes = prototype_service.validate_generation_staging(
                    prototype, stage, approved_pages, approved_endpoints
                )
                prototype_service.promote_generation_staging(prototype, stage, run.id)
            except prototype_service.ArtifactValidationError as exc:
                prototype_service.cleanup_generation_staging(prototype, stage)
                fail_run(
                    session,
                    prototype,
                    run,
                    error=f"{exc.code}: {exc.message}",
                    previous_page_count=previous_page_count,
                    trace=trace,
                )
                return False, {"code": exc.code, "message": exc.message}
            except Exception as exc:  # noqa: BLE001
                prototype_service.cleanup_generation_staging(prototype, stage)
                fail_run(
                    session,
                    prototype,
                    run,
                    error=f"PROTOTYPE_PROMOTE_FAILED: {type(exc).__name__}",
                    previous_page_count=previous_page_count,
                    trace=trace,
                )
                return False, {
                    "code": "PROTOTYPE_PROMOTE_FAILED",
                    "message": "原型产物发布失败，已保留原有效版本，请稍后重试",
                }
            prototype_service.refresh_stats(session, prototype)
            plan = dict(run.plan or {})
            if "failedPages" in plan:
                plan.pop("failedPages", None)
                run.plan = plan
            complete_generation(session, actor, prototype, run, routes=routes, trace=trace)
            return True, {"pageCount": int(prototype.page_count or 0), "pages": routes}
    finally:
        current_tenant_id.reset(token)


def finalize_execution_partial(
    actor: Actor,
    prototype_id: str,
    run_id: str,
    *,
    stage: Any,
    approved_pages: list[str],
    approved_endpoints: list[str],
    error: str,
    trace: dict[str, Any],
) -> tuple[bool, dict[str, Any]]:
    """部分页面失败时：校验并提升已完成页至正式产物，保留可预览页面并记录待补画失败页。"""
    written_ids = [str(p) for p in (trace.get("pagesWritten") or []) if str(p).strip()]
    if stage is None or not written_ids:
        return False, {}
    written_set = set(written_ids)
    failed_ids = [pid for pid in approved_pages if pid not in written_set]
    if not failed_ids:
        return False, {}

    token = current_tenant_id.set(actor.tenant_id)
    try:
        with Session(engine) as session:
            prototype = require_prototype_for_run(session, actor.tenant_id, prototype_id)
            run = require_run(session, prototype, run_id)
            try:
                routes = prototype_service.validate_generation_staging(
                    prototype,
                    stage,
                    approved_pages,
                    approved_endpoints,
                    allow_partial_missing=True,
                )
                prototype_service.promote_generation_staging(prototype, stage, run.id)
            except Exception:  # noqa: BLE001 - 部分产物检验不过时交由常规失败分支回滚清理
                return False, {}

            prototype_service.refresh_stats(session, prototype)
            prototype.status = "ready"
            prototype.updated_at = utcnow()
            plan = dict(run.plan or {})
            plan["failedPages"] = failed_ids
            plan["executionTrace"] = trace
            run.plan = plan
            run.status = "failed"
            run.error = (
                f"部分页面生成失败（{', '.join(failed_ids[:8])}），"
                f"已保留其余 {len(written_ids)} 页可预览：{error}"
            )[:500]
            run.finished_at = utcnow()
            session.add(run)
            session.add(prototype)
            audit_service.record(
                session,
                actor,
                object_type="prototype_run",
                object_id=run.id,
                action="partial_generated",
                after={
                    "prototype_id": prototype.id,
                    "page_count": prototype.page_count,
                    "written_pages": written_ids,
                    "failed_pages": failed_ids,
                },
            )
            session.commit()
            return True, {
                "partialSaved": True,
                "pageCount": int(prototype.page_count or 0),
                "pages": routes,
                "failedPages": failed_ids,
            }
    finally:
        current_tenant_id.reset(token)


def check_run_snapshot(actor: Actor, prototype_id: str, run_id: str) -> dict[str, Any]:
    """短事务查询原型与运行当前快照（供断线重连兜底）。"""
    token = current_tenant_id.set(actor.tenant_id)
    try:
        with Session(engine) as session:
            prototype = require_prototype_for_run(session, actor.tenant_id, prototype_id)
            prototype_service.require_prototype_access(session, prototype, actor)
            run = require_run(session, prototype, run_id)
            plan = dict(run.plan or {})
            return {
                "id": run.id,
                "mode": run.mode,
                "status": run.status,
                "error": run.error,
                "plan": plan,
                "executionTrace": plan.get("executionTrace"),
                "pageCount": int(prototype.page_count or 0),
            }
    finally:
        current_tenant_id.reset(token)


def complete_generation(
    session: Session,
    actor: Actor,
    prototype: Prototype,
    run: PrototypeRun,
    *,
    routes: list[Any],
    trace: dict[str, Any] | None = None,
) -> None:
    _attach_trace(run, trace)
    prototype.status = "ready"
    prototype.updated_at = utcnow()
    run.status = "completed"
    run.finished_at = utcnow()
    session.add(run)
    session.add(prototype)
    audit_service.record(
        session,
        actor,
        object_type="prototype_run",
        object_id=run.id,
        action="generated",
        after={
            "prototype_id": prototype.id,
            "page_count": prototype.page_count,
            "pages": routes,
            "approved_pages": run.plan.get("approvedPages") or [],
            "skills_read": (trace or {}).get("skillsRead") or [],
        },
    )
    project_id = prototype.project_id
    session.commit()
    if run.mode == "generate" and routes:
        from app.services.ai_document_jobs import after_prototype_published

        after_prototype_published(session, actor, project_id)


def run_trace_json(trace: dict[str, Any]) -> str:
    return json.dumps(trace, ensure_ascii=False)
