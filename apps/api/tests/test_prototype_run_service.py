"""原型运行状态流转下沉 prototype_run_service 后的契约测试。

覆盖的契约：
- start_run：generate 模式原型进入 generating，其他模式原型状态不动
- fail_run：generate 模式按 previous_page_count 恢复 ready/failed；非 generate 不动原型
- mark_run_completed / mark_run_failed 持久化并提交
- complete_generation：run completed + prototype ready + generated 审计事件
- audit_service.list_events：闭环审核按项目过滤；宽查询排除闭环审核
"""

from typing import Any, cast

import pytest
from app.core.actor import Actor
from app.core.db import engine
from app.models import AppUser, AuditEvent, Project, Prototype, PrototypeRun, Tenant
from app.services import audit_service, prototype_run_service, prototype_run_stream
from fastapi import HTTPException
from sqlmodel import Session, select


def _setup(*, prototype_status: str = "draft", page_count: int = 0) -> tuple[str, str, str]:
    """建租户/管理员/原型，返回 (tenant_id, admin_user_id, prototype_id)。"""
    with Session(engine) as session:
        tenant = Tenant(code=f"rt-{page_count}-{prototype_status}", name="运行测试租户")
        session.add(tenant)
        session.flush()
        admin = AppUser(
            tenant_id=tenant.id,
            email=f"admin-{tenant.code}@example.com",
            display_name="管理员",
            hashed_password="x",
            role="admin",
        )
        session.add(admin)
        session.flush()
        project = Project(tenant_id=tenant.id, code=f"P-{tenant.code}", name="运行测试项目")
        session.add(project)
        session.flush()
        prototype = Prototype(
            tenant_id=tenant.id,
            project_id=project.id,
            name="测试原型",
            status=prototype_status,
            page_count=page_count,
            created_by=admin.id,
        )
        session.add(prototype)
        session.commit()
        return tenant.id, admin.id, prototype.id


def _run(mode: str, prototype_id: str, tenant_id: str, *, plan: dict | None = None) -> PrototypeRun:
    with Session(engine) as session:
        run = PrototypeRun(
            tenant_id=tenant_id, prototype_id=prototype_id, mode=mode, plan=plan or {}
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run


def _load(session: Session, prototype_id: str, run_id: str) -> tuple[Prototype, PrototypeRun]:
    prototype = session.get(Prototype, prototype_id)
    run = session.get(PrototypeRun, run_id)
    assert prototype is not None and run is not None
    return prototype, run


def _load_run(session: Session, run_id: str) -> PrototypeRun:
    run = session.get(PrototypeRun, run_id)
    assert run is not None
    return run


def _load_prototype(session: Session, prototype_id: str) -> Prototype:
    prototype = session.get(Prototype, prototype_id)
    assert prototype is not None
    return prototype


def _actor(user_id: str, tenant_id: str) -> Actor:
    return Actor(user_id=user_id, tenant_id=tenant_id, role="admin", name="管理员")


def _fresh(fn):
    """在全新 session 里读取，验证 service 已提交。"""
    with Session(engine) as session:
        return fn(session)


def test_start_run_generate_marks_prototype_generating():
    tenant_id, admin_id, prototype_id = _setup()
    run = _run("generate", prototype_id, tenant_id)
    with Session(engine) as session:
        prototype, run_row = _load(session, prototype_id, run.id)
        prototype_run_service.start_run(session, prototype, run_row)
        # start_run 已显式提交：新 session 立即可见 running/generating，杜绝并发重入
        assert run_row.status == "running"
    assert _fresh(lambda s: s.get(Prototype, prototype_id)).status == "generating"
    row = _fresh(lambda s: s.get(PrototypeRun, run.id))
    assert (row.status, row.error) == ("running", None)


def test_start_run_plan_keeps_prototype_status():
    tenant_id, admin_id, prototype_id = _setup()
    run = _run("plan", prototype_id, tenant_id)
    with Session(engine) as session:
        prototype, run_row = _load(session, prototype_id, run.id)
        prototype_run_service.start_run(session, prototype, run_row)
    assert _fresh(lambda s: s.get(Prototype, prototype_id)).status == "draft"
    assert _fresh(lambda s: s.get(PrototypeRun, run.id)).status == "running"


def test_fail_run_generate_restores_ready_when_pages_existed():
    tenant_id, admin_id, prototype_id = _setup(prototype_status="generating", page_count=3)
    run = _run("generate", prototype_id, tenant_id)
    with Session(engine) as session:
        prototype, run_row = _load(session, prototype_id, run.id)
        prototype_run_service.fail_run(
            session,
            prototype,
            run_row,
            error="ARTIFACT_INVALID: bad page",
            previous_page_count=3,
        )
    assert _fresh(lambda s: s.get(Prototype, prototype_id)).status == "ready"
    row = _fresh(lambda s: s.get(PrototypeRun, run.id))
    assert row.status == "failed"
    assert row.error == "ARTIFACT_INVALID: bad page"


def test_fail_run_generate_marks_failed_when_no_pages():
    tenant_id, admin_id, prototype_id = _setup(prototype_status="generating", page_count=0)
    run = _run("generate", prototype_id, tenant_id)
    with Session(engine) as session:
        prototype, run_row = _load(session, prototype_id, run.id)
        prototype_run_service.fail_run(
            session, prototype, run_row, error="agent exited with 1", previous_page_count=0
        )
    assert _fresh(lambda s: s.get(Prototype, prototype_id)).status == "failed"


def test_fail_run_non_generate_leaves_prototype_alone():
    tenant_id, admin_id, prototype_id = _setup(prototype_status="ready", page_count=5)
    run = _run("plan", prototype_id, tenant_id)
    with Session(engine) as session:
        prototype, run_row = _load(session, prototype_id, run.id)
        prototype_run_service.fail_run(
            session, prototype, run_row, error="agent exited with 2", previous_page_count=5
        )
    assert _fresh(lambda s: s.get(Prototype, prototype_id)).status == "ready"
    assert _fresh(lambda s: s.get(PrototypeRun, run.id)).status == "failed"


def test_mark_run_completed_and_failed_persist():
    tenant_id, admin_id, prototype_id = _setup()
    run = _run("plan", prototype_id, tenant_id)
    with Session(engine) as session:
        prototype_run_service.mark_run_completed(session, _load_run(session, run.id))
    assert _fresh(lambda s: s.get(PrototypeRun, run.id)).status == "completed"
    with Session(engine) as session:
        prototype_run_service.mark_run_failed(session, _load_run(session, run.id), "boom")
    row = _fresh(lambda s: s.get(PrototypeRun, run.id))
    assert (row.status, row.error) == ("failed", "boom")


def test_complete_generation_writes_ready_run_and_audit():
    tenant_id, admin_id, prototype_id = _setup(prototype_status="generating", page_count=2)
    run = _run("generate", prototype_id, tenant_id, plan={"approvedPages": ["A01"]})
    trace = {
        "skillsRead": ["ui-admin/v1/SKILL.md"],
        "pagesWritten": ["A01"],
        "toolCalls": [{"name": "write_page", "ok": True}],
        "durationMs": 1200,
    }
    with Session(engine) as session:
        prototype, run_row = _load(session, prototype_id, run.id)
        prototype_run_service.complete_generation(
            session,
            _actor(admin_id, tenant_id),
            prototype,
            run_row,
            routes=["A01"],
            trace=trace,
        )
    assert _fresh(lambda s: s.get(Prototype, prototype_id)).status == "ready"
    saved_run = _fresh(lambda s: s.get(PrototypeRun, run.id))
    assert saved_run.status == "completed"
    assert saved_run.plan["executionTrace"] == trace
    with Session(engine) as session:
        events = session.exec(
            select(AuditEvent).where(
                AuditEvent.object_type == "prototype_run",
                AuditEvent.object_id == run.id,
                AuditEvent.action == "generated",
            )
        ).all()
    assert len(events) == 1
    after = events[0].after
    assert after is not None
    assert after["prototype_id"] == prototype_id
    assert after["pages"] == ["A01"]
    assert after["approved_pages"] == ["A01"]


def test_list_events_wide_query_excludes_closure_and_closure_filters_by_project():
    tenant_id, admin_id, prototype_id = _setup()
    actor = _actor(admin_id, tenant_id)
    with Session(engine) as session:
        audit_service.record(session, actor, object_type="atom", object_id="a1", action="created")
        audit_service.record(
            session,
            actor,
            object_type=audit_service.CLOSURE_REVIEW_OBJECT_TYPE,
            object_id="proj-1",
            action="reviewed",
        )
        audit_service.record(
            session,
            actor,
            object_type=audit_service.CLOSURE_REVIEW_OBJECT_TYPE,
            object_id="proj-2",
            action="reviewed",
        )
        session.commit()

        wide = audit_service.list_events(session, tenant_id=tenant_id, limit=100)
        assert {e.object_type for e in wide} == {"atom"}

        closure = audit_service.list_events(
            session,
            tenant_id=tenant_id,
            object_type=audit_service.CLOSURE_REVIEW_OBJECT_TYPE,
            object_id="proj-1",
            limit=100,
        )
        assert [e.object_id for e in closure] == ["proj-1"]


def _assert_conflict(session: Session, prototype: Prototype, code: str) -> None:
    with pytest.raises(HTTPException) as caught:
        prototype_run_service.ensure_no_conflicting_run(session, prototype)
    assert caught.value.status_code == 409
    assert cast(dict[str, Any], caught.value.detail)["code"] == code


def test_conflict_gate_rejects_when_prototype_generating():
    tenant_id, admin_id, prototype_id = _setup(prototype_status="generating")
    with Session(engine) as session:
        _assert_conflict(session, _load_prototype(session, prototype_id), "PROTOTYPE_GENERATING")


def test_conflict_gate_rejects_when_running_run_exists():
    tenant_id, admin_id, prototype_id = _setup()
    run = _run("generate", prototype_id, tenant_id)
    with Session(engine) as session:
        prototype_run_service.start_run(
            session, _load_prototype(session, prototype_id), _load_run(session, run.id)
        )
    with Session(engine) as session:
        _assert_conflict(session, _load_prototype(session, prototype_id), "PROTOTYPE_RUN_RUNNING")


def test_conflict_gate_allows_idle_prototype():
    tenant_id, admin_id, prototype_id = _setup(prototype_status="ready", page_count=2)
    with Session(engine) as session:
        prototype = _load_prototype(session, prototype_id)
        prototype_run_service.ensure_no_conflicting_run(session, prototype)


def test_sse_log_only_forwards_safe_prefixes():
    """子进程 stderr 已并入 stdout：原始堆栈/错误行不能作为 log 事件透传浏览器。"""
    assert prototype_run_stream.is_safe_log_line("[tool] write_page A01 完成")
    assert prototype_run_stream.is_safe_log_line("[page] A01 已写入")
    assert prototype_run_stream.is_safe_log_line("[plan] 共 3 页")
    assert not prototype_run_stream.is_safe_log_line("Traceback (most recent call last):")
    assert not prototype_run_stream.is_safe_log_line("    at Object.<anonymous> (/app/cli.js:1:1)")
    assert not prototype_run_stream.is_safe_log_line("[error] 桥接返回无法解析：{stderr 原文}")


def test_cancel_running_runs_and_recover_interrupted_runs():
    tenant_id, _admin_id, prototype_id = _setup(prototype_status="draft", page_count=2)
    run = _run("generate", prototype_id, tenant_id)
    with Session(engine) as session:
        proto = session.get(Prototype, prototype_id)
        assert proto is not None
        prototype_run_service.start_run(session, proto, run)
        assert proto.status == "generating"

        with pytest.raises(HTTPException) as exc:
            prototype_run_service.ensure_no_conflicting_run(session, proto)
        assert exc.value.status_code == 409

        cancelled = prototype_run_service.cancel_running_runs(session, proto, run.id)
        assert cancelled == [run.id]
        session.refresh(proto)
        session.refresh(run)
        assert run.status == "failed"
        assert proto.status == "ready"
        prototype_run_service.ensure_no_conflicting_run(session, proto)

    run2 = _run("generate", prototype_id, tenant_id)
    with Session(engine) as session:
        proto = session.get(Prototype, prototype_id)
        assert proto is not None
        prototype_run_service.start_run(session, proto, run2)
        recovered = prototype_run_service.recover_interrupted_runs(session)
        assert recovered >= 1
        session.refresh(proto)
        session.refresh(run2)
        assert run2.status == "failed"
        assert proto.status == "ready"
