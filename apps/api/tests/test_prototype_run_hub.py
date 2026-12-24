"""回归测试：原型后台 SSE Hub、多模型追踪、部分页面保留与断线重连兜底。"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Any, cast
from uuid import uuid4

from app.core.actor import ROLE_ADMIN, Actor
from app.core.db import engine
from app.models import AppUser, Project, Prototype, PrototypeRun, Tenant
from app.prototype import agent_bridge_pages
from app.prototype.bridge_context import RunContext
from app.prototype.core import project_config
from app.services import (
    ai_concurrency,
    audit_service,
    closure_review_service,
    guard_rules,
    prototype_run_hub,
    prototype_run_service,
    prototype_run_stream,
    prototype_service,
)
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from fastapi.testclient import TestClient
from sqlmodel import Session, select


def _setup_proto(*, code: str = "hub-test") -> tuple[Actor, str, str]:
    with Session(engine) as session:
        tenant = Tenant(code=code, name="Hub 测试租户")
        session.add(tenant)
        session.flush()
        admin = AppUser(
            tenant_id=tenant.id,
            email=f"{code}@example.com",
            display_name="管理员",
            hashed_password="x",
            role="admin",
        )
        session.add(admin)
        session.flush()
        project = Project(tenant_id=tenant.id, code=f"P-{code}", name="Hub 测试项目")
        session.add(project)
        session.flush()
        proto = Prototype(
            tenant_id=tenant.id,
            project_id=project.id,
            name="Hub 测试原型",
            status="draft",
            page_count=0,
            created_by=admin.id,
        )
        session.add(proto)
        session.commit()
        actor = Actor(
            user_id=admin.id,
            tenant_id=tenant.id,
            role="admin",
            email=admin.email,
            name=admin.display_name,
        )
        return actor, proto.id, project.id


def _create_run(
    tenant_id: str,
    prototype_id: str,
    *,
    mode: str = "generate",
    approved_pages: list[str] | None = None,
) -> PrototypeRun:
    with Session(engine) as session:
        run = PrototypeRun(
            tenant_id=tenant_id,
            prototype_id=prototype_id,
            mode=mode,
            plan={
                "prompt": "测试用例",
                "approvedPages": approved_pages or ["A01", "M01"],
                "approvedEndpoints": ["admin", "mobile"],
                "approved": True,
            },
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        return run


def _parse_sse(chunk: str | None) -> dict[str, Any]:
    assert chunk and chunk.startswith("data: ")
    return json.loads(chunk.removeprefix("data: ").strip())


def test_stream_records_models_warnings_and_partial_failed():
    trace = prototype_run_stream.new_trace()
    handled_w, sse_w = prototype_run_stream.consume_structured_line(
        "@@PAGE_WRITTEN@@"
        + json.dumps(
            {
                "id": "M01",
                "title": "首页",
                "channel": "mobile",
                "module": "门户",
                "htmlBytes": 2048,
                "regions": ["hero", "list"],
                "warnings": ["建议使用短文案"],
                "agentId": "prototype-mobile-agent",
                "model": "qwen/qwen3-coder",
                "thinkingLevel": "low",
            },
            ensure_ascii=False,
        ),
        "generate",
        trace,
    )
    assert handled_w is True
    ev_written = _parse_sse(sse_w)
    assert ev_written["type"] == "page_written"
    assert trace["pagesWritten"] == ["M01"]
    assert trace["modelsByAgent"] == {"prototype-mobile-agent": "qwen/qwen3-coder"}
    assert trace["thinkingByAgent"] == {"prototype-mobile-agent": "low"}
    assert trace["warnings"] == ["M01: 建议使用短文案"]

    handled_f, sse_f = prototype_run_stream.consume_structured_line(
        "@@PAGE_FAILED@@"
        + json.dumps(
            {
                "id": "A01",
                "channel": "admin",
                "agentId": "prototype-admin-agent",
                "model": "gpt-5.4",
                "thinkingLevel": "off",
                "error": "SINGLE_PAGE_TIMEOUT",
            },
            ensure_ascii=False,
        ),
        "generate",
        trace,
    )
    assert handled_f is True
    ev_failed = _parse_sse(sse_f)
    assert ev_failed["type"] == "page_failed"
    assert trace["failedPages"] == [
        {
            "id": "A01",
            "title": "A01",
            "error": "SINGLE_PAGE_TIMEOUT",
            "agentId": "prototype-admin-agent",
            "model": "gpt-5.4",
            "thinkingLevel": "off",
        }
    ]
    assert trace["modelsByAgent"]["prototype-admin-agent"] == "gpt-5.4"
    assert trace["thinkingByAgent"]["prototype-admin-agent"] == "off"

    handled_p, sse_p = prototype_run_stream.consume_structured_line(
        '@@PARTIAL_FAILED@@{"failedPages":["A01"]}',
        "generate",
        trace,
    )
    assert handled_p is True
    ev_partial = _parse_sse(sse_p)
    assert ev_partial["type"] == "partial_failed"
    assert ev_partial["data"]["failedPages"] == ["A01"]
    assert trace["partialFailedIds"] == ["A01"]


def test_finalize_config_drops_failed_skeleton_pages(tmp_path, monkeypatch):
    ctx = RunContext(
        tenant_id="ten_drop",
        project_id="prj_drop",
        prototype_id="prt_drop",
        project_root=tmp_path,
        output=tmp_path / "stage",
    )
    (ctx.output / "pages" / "admin").mkdir(parents=True, exist_ok=True)
    (ctx.output / "pages" / "mobile").mkdir(parents=True, exist_ok=True)
    (ctx.output / "pages" / "admin" / "a01.html").write_text(
        '<main data-region="main">A01</main>', encoding="utf-8"
    )
    (ctx.output / "pages" / "mobile" / "m02.html").write_text(
        '<!DOCTYPE html><html><body data-proto-skeleton="1">'
        '<main data-region="main"></main></body></html>',
        encoding="utf-8",
    )
    project_config.write_config_js(
        ctx.output,
        "部分保留测试",
        "v1.0",
        [
            {
                "id": "A01",
                "title": "概览",
                "module": "总览",
                "path": "./pages/admin/a01.html",
                "channel": "admin",
            },
            {
                "id": "M02",
                "title": "待生成",
                "module": "移动",
                "path": "./pages/mobile/m02.html",
                "channel": "mobile",
            },
        ],
    )
    monkeypatch.setattr(agent_bridge_pages, "require_context", lambda: ctx)
    res = agent_bridge_pages.action_finalize_config(
        {
            "planApproved": True,
            "name": "部分保留测试",
            "routes": [
                {
                    "id": "A01",
                    "title": "概览",
                    "module": "总览",
                    "path": "./pages/admin/a01.html",
                    "channel": "admin",
                }
            ],
            "pageOrder": ["A01", "M02"],
            "dropPages": ["M02"],
        }
    )
    assert res["ok"] is True
    assert res["data"]["routes"] == 1
    routes = project_config.read_routes(ctx.output / project_config.CONFIG_NAME)
    assert [r["id"] for r in routes] == ["A01"]


def test_finalize_execution_partial_promotes_ready_and_success_clears_failed(tmp_path):
    actor, proto_id, _ = _setup_proto(code="partial-flow")
    run1 = _create_run(actor.tenant_id, proto_id, approved_pages=["A01", "M01"])

    with Session(engine) as session:
        proto = session.get(Prototype, proto_id)
        assert proto is not None
        stage_ctx = prototype_service.prepare_generation_staging(proto, run1.id)
        prototype_run_service.start_run(session, proto, session.get(PrototypeRun, run1.id))  # type: ignore[arg-type]

    (stage_ctx.stage_dir / "pages" / "admin").mkdir(parents=True, exist_ok=True)
    (stage_ctx.stage_dir / "pages" / "admin" / "a01.html").write_text(
        '<!DOCTYPE html><html><body data-page-id="A01">'
        '<main data-region="main">概览</main>'
        '<script src="/static/annotate.js"></script></body></html>',
        encoding="utf-8",
    )
    project_config.write_config_js(
        stage_ctx.stage_dir,
        "部分成功",
        "v1.0",
        [
            {
                "id": "A01",
                "title": "概览",
                "module": "总览",
                "path": "./pages/admin/a01.html",
                "channel": "admin",
            }
        ],
    )

    trace = prototype_run_stream.new_trace()
    trace["pagesWritten"] = ["A01"]
    trace["failedPages"] = ["M01"]
    ok, payload = prototype_run_service.finalize_execution_partial(
        actor,
        proto_id,
        run1.id,
        stage=stage_ctx,
        approved_pages=["A01", "M01"],
        approved_endpoints=["admin", "mobile"],
        error="M01 timeout",
        trace=trace,
    )
    assert ok is True
    assert payload["partialSaved"] is True
    assert payload["failedPages"] == ["M01"]
    assert payload["pageCount"] == 1

    with Session(engine) as session:
        proto = session.get(Prototype, proto_id)
        r1 = session.get(PrototypeRun, run1.id)
        assert proto is not None and r1 is not None
        assert proto.status == "ready"
        assert proto.page_count == 1
        assert r1.status == "failed"
        assert (r1.plan or {}).get("failedPages") == ["M01"]

        # 补画全部完成后，finalize_execution_success 清理残留 failedPages
        stage_ok = prototype_service.prepare_generation_staging(proto, run1.id)
        prototype_run_service.start_run(session, proto, r1)

    (stage_ok.stage_dir / "pages" / "mobile").mkdir(parents=True, exist_ok=True)
    (stage_ok.stage_dir / "pages" / "mobile" / "m01.html").write_text(
        '<!DOCTYPE html><html><body data-page-id="M01">'
        '<main data-region="main">移动</main>'
        '<script src="/static/annotate.js"></script></body></html>',
        encoding="utf-8",
    )
    project_config.write_config_js(
        stage_ok.stage_dir,
        "部分成功",
        "v1.0",
        [
            {
                "id": "A01",
                "title": "概览",
                "module": "总览",
                "path": "./pages/admin/a01.html",
                "channel": "admin",
            },
            {
                "id": "M01",
                "title": "移动",
                "module": "门户",
                "path": "./pages/mobile/m01.html",
                "channel": "mobile",
            },
        ],
    )
    done_ok, done_payload = prototype_run_service.finalize_execution_success(
        actor,
        proto_id,
        run1.id,
        mode="generate",
        stage=stage_ok,
        approved_pages=["A01", "M01"],
        approved_endpoints=["admin", "mobile"],
        previous_page_count=1,
        trace=prototype_run_stream.new_trace(),
    )
    assert done_ok is True
    assert done_payload["pageCount"] == 2
    with Session(engine) as session:
        r1 = session.get(PrototypeRun, run1.id)
        assert r1 is not None
        assert r1.status == "completed"
        assert "failedPages" not in (r1.plan or {})


def test_hub_disconnect_does_not_abort_and_replays_history(monkeypatch):
    actor = Actor(
        user_id="u_hub",
        tenant_id="t_hub",
        role="admin",
        email="hub@example.com",
        name="Hub",
    )

    class _FakeProc:
        returncode = 0

        def kill(self) -> None:
            return None

    async def fake_exec(*_args: Any, **_kwargs: Any) -> _FakeProc:
        return _FakeProc()

    async def fake_pump(
        _proc: Any,
        _run: Any,
        trace: dict[str, Any],
        _logs: list[str],
        *,
        started: float,
        timeout_seconds: int,
    ):
        await asyncio.sleep(0.03)
        trace["pagesWritten"].append("A01")
        yield (
            "sse",
            prototype_run_stream.sse_event({"type": "page_written", "data": {"id": "A01"}}),
        )
        await asyncio.sleep(0.05)
        yield ("exit", 0)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr(prototype_run_stream, "pump_agent_output", fake_pump)
    monkeypatch.setattr(ai_concurrency, "prototype_slot_pressure", lambda: (True, 2))
    monkeypatch.setattr(
        prototype_run_service,
        "build_agent_argv",
        lambda *_a, **_kw: ["node", "cli.js"],
    )
    monkeypatch.setattr(
        prototype_run_service,
        "finalize_execution_success",
        lambda *_a, **_kw: (True, {"pageCount": 1, "pages": [{"id": "A01"}]}),
    )

    run_stub = PrototypeRun(
        id="run_hub_1",
        tenant_id=actor.tenant_id,
        prototype_id="prt_hub_1",
        mode="plan",
        plan={"approvedPages": ["A01"]},
    )
    proto_stub = Prototype(
        id="prt_hub_1",
        tenant_id=actor.tenant_id,
        project_id="prj_hub_1",
        name="Hub",
        created_by=actor.user_id,
    )
    ctx = {
        "mode": "plan",
        "stage": None,
        "run_id": run_stub.id,
        "prototype_id": proto_stub.id,
        "previous_page_count": 0,
        "plan": run_stub.plan,
        "seeded_pages": [],
        "approved_pages": ["A01"],
        "approved_endpoints": ["admin"],
        "snapshot_proto": proto_stub,
        "snapshot_run": run_stub,
        "env": {},
    }

    async def scenario() -> tuple[list[str], list[str], bool]:
        prototype_run_hub._HUB.clear()
        state = prototype_run_hub.start_execution(actor, ctx, timeout_seconds=30)

        # 第一个订阅者在收到首条 plan 后模拟浏览器离开/断开
        first_seen: list[str] = []
        stream1 = cast(AsyncGenerator[str, None], prototype_run_hub.stream_state(state))
        first_chunk = await anext(stream1)
        first_seen.append(first_chunk)
        await stream1.aclose()

        # 等待后台 worker 跑完
        assert state.task is not None
        await state.task

        # 切回页面重连：完整重放队列提示、page_written 与 done
        replayed: list[str] = []
        async for chunk in prototype_run_hub.stream_state(state):
            replayed.append(chunk)
        return first_seen, replayed, state.finished

    first_seen, replayed, is_finished = asyncio.run(scenario())
    assert len(first_seen) == 1
    assert is_finished is True
    joined = "".join(replayed)
    assert "当前生成并发较高" in joined
    assert '"page_written"' in joined
    assert '"done"' in joined


def test_hub_cancel_and_snapshot_fallback():
    actor, proto_id, _ = _setup_proto(code="hub-fallback")
    run = _create_run(actor.tenant_id, proto_id, approved_pages=["A01"])
    with Session(engine) as session:
        proto = session.get(Prototype, proto_id)
        r = session.get(PrototypeRun, run.id)
        assert proto is not None and r is not None
        r.status = "failed"
        r.error = "M02 超时"
        r.plan = {**(r.plan or {}), "failedPages": ["M02"]}
        session.add(r)
        session.commit()

    async def read_fallback() -> str:
        chunks: list[str] = []
        async for chunk in prototype_run_hub.stream_snapshot_fallback(actor, proto_id, run.id):
            chunks.append(chunk)
        return "".join(chunks)

    payload = asyncio.run(read_fallback())
    assert '"PROTOTYPE_PARTIAL_FAILED"' in payload
    assert '"M02"' in payload
    assert '"done"' in payload

    # 未入 hub 的 runId 调用 cancel 返回 False；入 hub 的状态标记 cancelled
    prototype_run_hub._HUB.clear()
    assert prototype_run_hub.cancel("missing") is False
    state = prototype_run_hub.RunStreamState(
        run_id="r_cancel",
        prototype_id=proto_id,
        tenant_id=actor.tenant_id,
        mode="generate",
    )
    prototype_run_hub._HUB["r_cancel"] = state
    assert prototype_run_hub.cancel("r_cancel") is True
    assert state.cancelled is True


def test_events_and_cancel_routes_replay_and_abort(client: TestClient):
    proj_resp = client.post(
        "/api/v1/projects",
        json={"code": f"P-HUB-{uuid4().hex[:6]}", "name": "重连路由测试"},
    )
    assert proj_resp.status_code == 200, proj_resp.text
    proj_id = proj_resp.json()["id"]
    req_resp = client.post(
        f"/api/v1/projects/{proj_id}/requirements",
        json={"origin": "greenfield", "name": "重连核心功能", "estimate": {"backend": 4}},
    )
    assert req_resp.status_code == 200, req_resp.text
    with Session(engine) as session:
        t_row = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        admin_actor = Actor(user_id="dev-admin", tenant_id=t_row.id, role=ROLE_ADMIN)
        scope = closure_review_service.build_scope(session, admin_actor, proj_id)
        session.add(
            audit_service.record(
                session,
                admin_actor,
                object_type=CLOSURE_REVIEW_OBJECT_TYPE,
                object_id=proj_id,
                action="reviewed",
                after={
                    "scope_hash": canonical_hash(scope),
                    "verdict": "closed",
                    "summary": "测试前置闭环通过。",
                    "issues": [],
                    "model": "test/closure",
                    "round": 1,
                    "waived_count": 0,
                },
            )
        )
        session.commit()
    proto_resp = client.post(
        "/api/v1/prototypes",
        json={"project_id": proj_id, "name": "重连测试原型"},
    )
    assert proto_resp.status_code == 200, proto_resp.text
    proto = proto_resp.json()

    run_resp = client.post(
        f"/api/v1/prototypes/{proto['id']}/runs",
        json={"mode": "generate", "prompt": "测试重连"},
    )
    assert run_resp.status_code == 200, run_resp.text
    run_id = run_resp.json()["id"]

    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        tenant_id = tenant.id
        proto_row = session.get(Prototype, proto["id"])
        run_row = session.get(PrototypeRun, run_id)
        assert proto_row is not None and run_row is not None
        prototype_run_service.start_run(session, proto_row, run_row)

    # 1) Hub 中有已完成状态时，GET /events 重放历史事件流
    prototype_run_hub._HUB.clear()
    state = prototype_run_hub.RunStreamState(
        run_id=run_id,
        prototype_id=proto["id"],
        tenant_id=tenant_id,
        mode="generate",
    )
    state.publish(prototype_run_stream.sse_event({"type": "page_written", "data": {"id": "A01"}}))
    state.publish(
        prototype_run_stream.sse_event({"type": "done", "mode": "generate", "code": 0, "data": {}})
    )
    state.finish()
    prototype_run_hub._HUB[run_id] = state

    ev_resp = client.get(f"/api/v1/prototypes/{proto['id']}/runs/{run_id}/events")
    assert ev_resp.status_code == 200, ev_resp.text
    assert '"page_written"' in ev_resp.text
    assert '"done"' in ev_resp.text

    # 2) POST /cancel 同步标记 hub 状态 cancelled 并落库 run.status=failed
    active_state = prototype_run_hub.RunStreamState(
        run_id=run_id,
        prototype_id=proto["id"],
        tenant_id=tenant_id,
        mode="generate",
    )
    prototype_run_hub._HUB[run_id] = active_state
    cancel_resp = client.post(f"/api/v1/prototypes/{proto['id']}/runs/{run_id}/cancel")
    assert cancel_resp.status_code == 200, cancel_resp.text
    assert active_state.cancelled is True

    # 3) Hub 清空后 GET /events 走数据库快照兜底重放终态
    prototype_run_hub._HUB.clear()
    fallback_resp = client.get(f"/api/v1/prototypes/{proto['id']}/runs/{run_id}/events")
    assert fallback_resp.status_code == 200, fallback_resp.text
    assert '"PROTOTYPE_GENERATION_FAILED"' in fallback_resp.text
    assert '"done"' in fallback_resp.text


def test_guard_rules_drive_concurrency_and_timeouts(tmp_path, monkeypatch):
    monkeypatch.setattr(guard_rules, "OVERRIDE_PATH", tmp_path / "guard-rules.json")
    assert prototype_run_service.default_page_concurrency() == 5
    coordinator = ai_concurrency._PrototypeCoordinator()
    assert coordinator._effective_limit() == 4

    guard_rules.update(
        {
            "prototype.pageConcurrency": 2,
            "prototype.maxConcurrentRuns": 6,
            "prototype.pageTimeoutSeconds": 150,
            "prototype.bridgeCallTimeoutSeconds": 45,
        }
    )
    assert prototype_run_service.default_page_concurrency() == 2
    assert coordinator._effective_limit() == 6
    # 5 页 / 2 并发 = 3 波，单页预算 max(120, 150+35)=185 => 150 + 3*185 = 705
    assert prototype_run_service.generation_timeout_seconds(5) == 705
    assert guard_rules.get_int("prototype.bridgeCallTimeoutSeconds") == 45
