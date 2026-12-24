"""流式装配 SSE 的 run 事件契约。

前端在流式期间用 run 事件预下发的 run_id 做去重，避免把上一轮已落库的
回复误当成实时气泡隐藏；流结束的 done 事件里的 run.id 才是权威值。
"""

import io
import json
import logging
import os
import shutil
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from app.core.actor import Actor
from app.core.config import settings
from app.core.db import engine
from app.models import AppUser, Atom, AtomVersion, Tenant
from app.services import (
    ai_config_service,
    ai_requirement_chat_run,
    ai_requirement_process,
    ai_requirement_service,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, select


def _parse_sse(text: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for chunk in text.split("\n\n"):
        for line in chunk.splitlines():
            if line.startswith("data:"):
                events.append(json.loads(line[len("data:") :].strip()))
    return events


def _project(client) -> dict:
    response = client.post(
        "/api/v1/projects",
        json={"code": "P-AGENT-STREAM", "name": "流式装配"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _fake_stream(
    reply: str = "已收到需求",
) -> Any:
    # 路由以 (payload, tool_session, actor) 调用；假实现忽略后两个参数。
    def gen(
        _payload: dict[str, Any],
        _session: Any = None,
        _actor: Any = None,
    ) -> Iterator[dict[str, Any]]:
        yield {"type": "delta", "text": reply}
        yield {
            "type": "result",
            "result": {
                "ok": True,
                "model": "test-model",
                "data": {"reply": reply, "questions": []},
            },
        }

    return gen


def _stream(client, project_id: str, message: str, idempotency_key: str) -> list[dict[str, Any]]:
    response = client.post(
        "/api/v1/agent/chat/stream",
        json={
            "project_id": project_id,
            "message": message,
            "idempotency_key": idempotency_key,
        },
    )
    assert response.status_code == 200, response.text
    return _parse_sse(response.text)


def test_stream_starts_with_run_event_and_done_reuses_the_id(client, monkeypatch):
    project = _project(client)
    monkeypatch.setattr(ai_requirement_service, "iter_chat_stream_events", _fake_stream())

    events = _stream(client, project["id"], "做一个订单退款", "stream-key-1")

    assert [event["type"] for event in events] == ["run", "delta", "done"]
    run_id = events[0]["run_id"]
    assert isinstance(run_id, str) and run_id
    # 非幂等场景：落库的 run 沿用流开始时下发的同一个 id
    # （done.run 是 AssemblyRunDetail: {run, candidates}）
    assert events[-1]["run"]["run"]["id"] == run_id


def test_idempotent_replay_keeps_done_run_id_authoritative(client, monkeypatch):
    project = _project(client)
    monkeypatch.setattr(ai_requirement_service, "iter_chat_stream_events", _fake_stream())

    first = _stream(client, project["id"], "做一个订单退款", "stream-key-dup")
    first_run_id = first[-1]["run"]["run"]["id"]

    # 同一幂等键重放：run 事件仍下发新预生成的提示 id，
    # 但 create_chat_run 命中已有 run，done 必须返回既有 run.id。
    second = _stream(client, project["id"], "做一个订单退款", "stream-key-dup")

    assert second[0]["type"] == "run"
    assert second[0]["run_id"] != first_run_id
    assert second[-1]["run"]["run"]["id"] == first_run_id
    assert second[-1]["run"]["run"]["id"] != second[0]["run_id"]


def test_non_stream_chat_still_generates_its_own_run_id(client, monkeypatch):
    project = _project(client)
    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda _payload: {
            "ok": True,
            "model": "test-model",
            "data": {"reply": "你好", "questions": []},
        },
    )

    response = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project["id"], "message": "做一个订单退款"},
    )

    assert response.status_code == 200, response.text
    run = response.json()["run"]
    assert run["id"].startswith("arun_")


# ---------------------------------------------------------------------------
# 双向 NDJSON：tool_request / tool_response、预算保护与流式落库一致
# ---------------------------------------------------------------------------


class _RecordingStdin:
    """关闭后仍可读回写入内容，便于断言 Python 的 tool_response。"""

    def __init__(self) -> None:
        self.chunks: list[str] = []
        self.closed = False

    def write(self, text: str) -> int:
        self.chunks.append(text)
        return len(text)

    def flush(self) -> None:
        return None

    def close(self) -> None:
        self.closed = True

    def getvalue(self) -> str:
        return "".join(self.chunks)


class _FakeProc:
    """按脚本吐出 NDJSON，并把 Python 写回 stdin 的内容留在缓冲区里。"""

    def __init__(self, records: list[dict[str, Any]]) -> None:
        self.stdout = iter([json.dumps(row, ensure_ascii=False) + "\n" for row in records])
        self.stdin = _RecordingStdin()
        self.stderr = None
        self.returncode = 0

    def poll(self) -> int:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        return 0

    def terminate(self) -> None:
        self.returncode = -15

    def kill(self) -> None:
        self.returncode = -9


def _admin_actor() -> Actor:
    with Session(engine) as session:
        user = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        return Actor(user_id=user.id, tenant_id=user.tenant_id, role="admin")


def test_tool_request_round_trip_and_visible_text_wins_over_reply(client, monkeypatch):
    project = _project(client)
    records = [
        {"type": "tool_request", "id": "1", "name": "inspect_project_scope", "args": {}},
        {"type": "delta", "text": "已查到项目范围。"},
        {
            "type": "done",
            "result": {
                "ok": True,
                "model": "test-model",
                "data": {"reply": "兜底正文", "questions": []},
            },
        },
    ]
    proc = _FakeProc(records)
    monkeypatch.setattr(ai_requirement_chat_run, "spawn_agent", lambda: proc)
    payload = {"project": {"id": project["id"]}}

    with Session(engine) as session:
        with ai_requirement_chat_run.tool_execution_context(session, _admin_actor()):
            events = list(ai_requirement_chat_run.iter_stream_events(payload))

    assert [event["type"] for event in events] == [
        "tool_call",
        "tool_call",
        "delta",
        "result",
    ]
    assert events[-1]["result"]["data"]["reply"] == "已查到项目范围。"
    written = [json.loads(line) for line in proc.stdin.getvalue().splitlines()]
    assert written[0]["type"] == "init"
    assert written[0]["payload"]["project"]["id"] == project["id"]
    assert written[1]["type"] == "tool_response"
    assert written[1]["id"] == "1" and written[1]["ok"] is True


def test_tool_round_budget_rejects_the_ninth_call(client, monkeypatch):
    project = _project(client)
    records = [
        {"type": "tool_request", "id": str(index), "name": "inspect_project_scope", "args": {}}
        for index in range(9)
    ]
    records.append({"type": "done", "result": {"ok": True, "model": "t", "data": {}}})
    proc = _FakeProc(records)
    monkeypatch.setattr(ai_requirement_chat_run, "spawn_agent", lambda: proc)

    with Session(engine) as session:
        with ai_requirement_chat_run.tool_execution_context(session, _admin_actor()):
            list(ai_requirement_chat_run.iter_stream_events({"project": {"id": project["id"]}}))

    responses = [
        json.loads(line)
        for line in proc.stdin.getvalue().splitlines()
        if json.loads(line).get("type") == "tool_response"
    ]
    assert len(responses) == 9
    assert all(response["ok"] is True for response in responses[:8])
    assert responses[8]["ok"] is False
    assert "最多" in responses[8]["error"]


def test_stream_deltas_are_persisted_as_assistant_text(client, monkeypatch):
    """落库正文必须与用户实际看到的流式文本一致，而不是工具里的兜底 reply。"""
    project = _project(client)
    records = [
        {"type": "delta", "text": "本轮新增 2 项功能。"},
        {"type": "delta", "text": "共复用 1 个标准资产。"},
        {
            "type": "done",
            "result": {
                "ok": True,
                "model": "test-model",
                "data": {"reply": "不该落库的兜底", "questions": [], "system_features": []},
            },
        },
    ]
    monkeypatch.setattr(ai_requirement_chat_run, "spawn_agent", lambda: _FakeProc(records))

    events = _stream(client, project["id"], "补充两个功能", "stream-delta-key")

    assert [event["type"] for event in events] == ["run", "delta", "delta", "done"]
    assert events[1]["text"] + events[2]["text"] == "本轮新增 2 项功能。共复用 1 个标准资产。"
    assert events[-1]["run"]["run"]["assistant_text"] == "本轮新增 2 项功能。共复用 1 个标准资产。"


# ---------------------------------------------------------------------------
# 路由接线：真实 HTTP 路由把请求 actor 接进工具执行
# ---------------------------------------------------------------------------


def _seed_published_atom(tenant_id: str, code: str, name: str) -> None:
    from app.services.search_service_reindex import reindex_atom

    with Session(engine) as session:
        atom = Atom(
            tenant_id=tenant_id,
            code=code,
            name=name,
            module_path="路由/接线",
            status="published",
        )
        session.add(atom)
        session.flush()
        version = AtomVersion(
            tenant_id=tenant_id,
            atom_id=atom.id,
            semver="1.0.0",
            status="published",
            statement=f"{name}说明",
            content_hash=f"hash-{code}",
            estimate={"backend": 1},
        )
        session.add(version)
        session.flush()
        atom.current_version_id = version.id
        session.add(atom)
        session.commit()
        reindex_atom(session, atom.id)
        session.commit()


def _default_tenant_id() -> str:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        return tenant.id


def test_stream_route_executes_tools_with_the_request_actor(client, monkeypatch):
    project = _project(client)
    _seed_published_atom(_default_tenant_id(), "REQ-ROUTE-STREAM", "路由流式检索")
    records = [
        {
            "type": "tool_request",
            "id": "1",
            "name": "search_standard_assets",
            "args": {"query": "路由流式检索", "tier": "atom"},
        },
        {"type": "delta", "text": "已查到标准功能。"},
        {
            "type": "done",
            "result": {
                "ok": True,
                "model": "test-model",
                "data": {"reply": "已查到标准功能。", "questions": []},
            },
        },
    ]
    proc = _FakeProc(records)
    monkeypatch.setattr(ai_requirement_chat_run, "spawn_agent", lambda: proc)

    events = _stream(client, project["id"], "查一下路由流式检索", "stream-route-key")

    assert [event["type"] for event in events] == [
        "run",
        "tool_call",
        "tool_call",
        "delta",
        "done",
    ]
    responses = [json.loads(line) for line in proc.stdin.getvalue().splitlines()]
    tool_response = next(row for row in responses if row.get("type") == "tool_response")
    assert tool_response["ok"] is True
    assert [row["code"] for row in tool_response["data"]["atoms"]] == ["REQ-ROUTE-STREAM"]


def test_non_stream_chat_executes_tools_with_the_request_actor(client, monkeypatch, tmp_path):
    project = _project(client)
    _seed_published_atom(_default_tenant_id(), "REQ-ROUTE-SYNC", "路由同步检索")
    models = tmp_path / "models.json"
    settings = tmp_path / "settings.json"
    models.write_text('{"providers": {}}', encoding="utf-8")
    settings.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ai_config_service, "MODELS_PATH", models)
    monkeypatch.setattr(ai_config_service, "SETTINGS_PATH", settings)
    records = [
        {
            "type": "tool_request",
            "id": "1",
            "name": "search_standard_assets",
            "args": {"query": "路由同步检索", "tier": "atom"},
        },
        {
            "type": "done",
            "result": {
                "ok": True,
                "model": "test-model",
                "data": {
                    "reply": "同步路径已查到。",
                    "questions": [],
                    "system_features": [
                        {
                            "module_l1": "路由",
                            "name": "路由同步检索",
                            "atom_code": "REQ-ROUTE-SYNC",
                            "origin": "reuse",
                            "priority": "P1",
                            "terminal": "PC Web 管理后台",
                            "role": "运维值班员",
                            "layer": "frontend",
                            "page": "路由同步检索页",
                        }
                    ],
                },
            },
        },
    ]
    proc = _FakeProc(records)
    monkeypatch.setattr(ai_requirement_chat_run, "spawn_agent", lambda: proc)

    response = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project["id"], "message": "查一下路由同步检索"},
    )

    assert response.status_code == 200, response.text
    responses = [json.loads(line) for line in proc.stdin.getvalue().splitlines()]
    tool_response = next(row for row in responses if row.get("type") == "tool_response")
    assert tool_response["ok"] is True
    assert [row["code"] for row in tool_response["data"]["atoms"]] == ["REQ-ROUTE-SYNC"]
    assert response.json()["candidates"][0]["atom_code"] == "REQ-ROUTE-SYNC"


def test_sql_errors_are_sanitized_before_reaching_the_model(client, monkeypatch):
    project = _project(client)

    def failing(*_args, **_kwargs):
        raise SQLAlchemyError("relation atom_secret_table does not exist")

    monkeypatch.setattr(ai_requirement_chat_run.ai_requirement_tools, "execute_tool", failing)
    records = [
        {
            "type": "tool_request",
            "id": "1",
            "name": "search_standard_assets",
            "args": {"query": "x"},
        },
        {"type": "done", "result": {"ok": True, "model": "t", "data": {}}},
    ]
    proc = _FakeProc(records)
    monkeypatch.setattr(ai_requirement_chat_run, "spawn_agent", lambda: proc)

    with Session(engine) as session:
        with ai_requirement_chat_run.tool_execution_context(session, _admin_actor()):
            list(ai_requirement_chat_run.iter_stream_events({"project": {"id": project["id"]}}))

    responses = [json.loads(line) for line in proc.stdin.getvalue().splitlines()]
    tool_response = next(row for row in responses if row.get("type") == "tool_response")
    assert tool_response["ok"] is False
    assert tool_response["error"] == "查询暂时不可用，请稍后重试"
    assert "atom_secret_table" not in proc.stdin.getvalue()


def test_tool_channel_sanitizes_connection_level_sql_errors():
    """Session 建立/收尾阶段的原始 SQL 错误也不能透传给模型。"""
    proc: Any = _FakeProc([])

    def failing(_name, _args):
        raise SQLAlchemyError("connection failed for secret_table")

    channel = ai_requirement_chat_run._ToolChannel(failing, "proj_1")
    channel.handle(proc, {"id": "1", "name": "search_standard_assets", "args": {}})

    response = json.loads(proc.stdin.getvalue().splitlines()[-1])
    assert response["ok"] is False
    assert response["error"] == "查询暂时不可用，请稍后重试"
    assert "secret_table" not in proc.stdin.getvalue()


def test_real_node_pipe_survives_large_stderr_and_returns_tool_data(client, monkeypatch, tmp_path):
    """真实 Node↔Python 管道：stderr 超 64KB 不互锁，工具帧往返可用。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("node 不可用")
    project = _project(client)
    _seed_published_atom(_default_tenant_id(), "REQ-E2E-PIPE", "冷库温控巡检")
    protocol = (
        Path(__file__).resolve().parents[2]
        / "agents"
        / "requirement-agent"
        / "src"
        / "requirement-protocol.js"
    )
    assert protocol.exists(), protocol
    script = tmp_path / "e2e-tool-client.mjs"
    script.write_text(
        """
import { createLineReader, createToolClient } from __PROTOCOL__
const reader = createLineReader(process.stdin)
const first = await reader.next()
if (!first) process.exit(2)
process.stderr.write('x'.repeat(70000))
const emit = (record) => process.stdout.write(JSON.stringify(record) + '\\n')
const client = createToolClient({ reader, emit })
const result = await client.call('search_standard_assets', { query: '冷库温控巡检' })
const code = result.ok ? result.data.atoms[0].code : ''
emit({ type: 'delta', text: result.ok ? '已查到 ' + code : '查询失败：' + result.error })
emit({ type: 'done', result: { ok: true, model: 'e2e', data: { reply: code, questions: [] } } })
""".replace("__PROTOCOL__", json.dumps(protocol.as_uri())),
        encoding="utf-8",
    )

    def spawn() -> subprocess.Popen[str]:
        return subprocess.Popen(
            [node, str(script)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

    monkeypatch.setattr(ai_requirement_chat_run, "spawn_agent", spawn)
    payload = {"project": {"id": project["id"]}, "message": "冷库要温控巡检"}

    events = list(ai_requirement_chat_run.iter_stream_events(payload, actor=_admin_actor()))

    assert [event["type"] for event in events] == [
        "tool_call",
        "tool_call",
        "delta",
        "result",
    ]
    assert "REQ-E2E-PIPE" in events[2]["text"]
    assert events[3]["result"]["data"]["reply"] == events[2]["text"]


def test_subprocess_stderr_is_logged_but_never_in_the_client_error(client, monkeypatch, caplog):
    """C: 子进程 stderr 尾部只进服务端日志，对外保留固定通用文案。"""
    project = _project(client)
    marker = "STDERR-LEAK-MARKER-93f2"
    prepared = ai_requirement_process.StderrTail()
    prepared.start(io.StringIO(marker + "\n"))
    deadline = time.monotonic() + 5
    while marker not in prepared.text() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert marker in prepared.text()

    monkeypatch.setattr(ai_requirement_chat_run, "StderrTail", lambda: prepared)
    monkeypatch.setattr(ai_requirement_chat_run, "spawn_agent", lambda: _FakeProc([]))
    with caplog.at_level(logging.WARNING):
        events = list(
            ai_requirement_chat_run.iter_stream_events(
                {"project": {"id": project["id"]}}, actor=_admin_actor()
            )
        )

    assert events == [{"type": "error", "error": "模型没有返回可用结果，请稍后重试"}]
    assert marker not in json.dumps(events, ensure_ascii=False)
    assert marker in caplog.text


def test_stderr_tail_drains_more_than_the_pipe_buffer_without_blocking():
    """I: stderr 超过 64KB 时不与子进程互锁，且只保留尾部。"""
    read_fd, write_fd = os.pipe()
    reader = os.fdopen(read_fd, "r", encoding="utf-8")
    tail = ai_requirement_process.StderrTail(limit=3000)
    tail.start(reader)
    payload = "".join(f"line-{index:03d}-" + "x" * 900 + "\n" for index in range(100))
    payload += "TAIL-MARKER\n"

    def writer() -> None:
        with os.fdopen(write_fd, "w", encoding="utf-8") as stream:
            stream.write(payload)

    thread = threading.Thread(target=writer, daemon=True)
    thread.start()
    try:
        thread.join(timeout=5)
        assert not thread.is_alive(), "stderr 写入被管道缓冲阻塞，说明没有被排空"
        deadline = time.monotonic() + 5
        while "TAIL-MARKER" not in tail.text() and time.monotonic() < deadline:
            time.sleep(0.01)
        text = tail.text()
    finally:
        reader.close()
    assert "TAIL-MARKER" in text
    assert len(text) <= 3000


def test_idle_watchdog_ignores_a_timer_from_an_older_generation():
    """N: 过期计时器不能再杀进程，只有当前 generation 的到期才生效。"""
    proc: Any = _FakeProc([])
    proc.returncode = 0
    watchdog = ai_requirement_process.IdleWatchdog(proc, 60)
    stale = watchdog._generation
    watchdog.touch()
    watchdog._expire(stale)
    assert watchdog.fired is False
    watchdog._expire(watchdog._generation)
    assert watchdog.fired is True
    watchdog.cancel()


def test_node_model_error_raw_text_is_logged_but_client_gets_generic_text(
    client, monkeypatch, caplog
):
    """D: Node 的 SDK 原始报错只进服务端日志，流式与同步都回固定文案。"""
    project = _project(client)
    marker = "SDK-RAW-ERROR-MARKER-7c41"
    records = [{"type": "error", "error": marker + " (provider 500 body)", "model": "m"}]

    monkeypatch.setattr(ai_requirement_chat_run, "spawn_agent", lambda: _FakeProc(records))
    with caplog.at_level(logging.WARNING):
        events = _stream(client, project["id"], "做一个订单退款", "stream-sdk-error")
    assert [event["type"] for event in events] == ["run", "error"]
    assert events[-1]["error"] == "模型调用失败"
    assert marker not in json.dumps(events, ensure_ascii=False)
    assert marker in caplog.text

    caplog.clear()
    monkeypatch.setattr(ai_requirement_chat_run, "spawn_agent", lambda: _FakeProc(records))
    with caplog.at_level(logging.WARNING):
        response = client.post(
            "/api/v1/agent/chat",
            json={"project_id": project["id"], "message": "做一个订单退款"},
        )
    assert response.status_code == 502, response.text
    assert response.json()["error"]["message"] == "模型调用失败"
    assert marker not in response.text
    assert marker in caplog.text
