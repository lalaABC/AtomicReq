"""回归测试：确保 RLS 启动检查幂等不抢排他锁，且流式对话鉴权不长持数据库事务。"""

from __future__ import annotations

import inspect
from unittest.mock import MagicMock, patch

from app.api.routes import agent as agent_routes
from app.core import actor as actor_mod
from app.core.rls import CHILD_POLICY_SQL, TENANT_TABLES, ensure_rls_policies


def test_ensure_rls_policies_skips_alter_table_when_already_configured():
    all_tables = (*TENANT_TABLES, *CHILD_POLICY_SQL)
    conn = MagicMock()
    executed: list[str] = []

    def fake_execute(stmt, _params=None):
        sql = str(stmt)
        executed.append(sql)
        result = MagicMock()
        if "pg_class" in sql:
            result.all.return_value = [(t, True, True) for t in all_tables]
        elif "pg_policies" in sql:
            result.all.return_value = [(t,) for t in all_tables]
        return result

    conn.execute.side_effect = fake_execute
    ensure_rls_policies(conn)
    assert len(executed) == 2
    assert not any("ALTER TABLE" in sql or "DROP POLICY" in sql for sql in executed)


def test_ensure_rls_policies_applies_only_to_missing_tables():
    all_tables = (*TENANT_TABLES, *CHILD_POLICY_SQL)
    missing = TENANT_TABLES[0]
    conn = MagicMock()
    executed: list[str] = []

    def fake_execute(stmt, _params=None):
        sql = str(stmt)
        executed.append(sql)
        result = MagicMock()
        if "pg_class" in sql:
            result.all.return_value = [(t, t != missing, t != missing) for t in all_tables]
        elif "pg_policies" in sql:
            result.all.return_value = [(t,) for t in all_tables if t != missing]
        return result

    conn.execute.side_effect = fake_execute
    ensure_rls_policies(conn)
    alters = [sql for sql in executed if "ALTER TABLE" in sql]
    assert alters and all(f'"{missing}"' in sql for sql in alters)


def test_stream_chat_run_uses_short_lived_actor_session():
    sig = inspect.signature(agent_routes.stream_chat_run)
    actor_param = sig.parameters["actor"]
    assert "ShortSessionActorDep" in str(actor_param.annotation)

    dummy_actor = actor_mod.Actor(user_id="u1", tenant_id="t1", role="pm")
    closed = {"flag": False}

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            closed["flag"] = True

    with (
        patch.object(actor_mod, "Session", return_value=FakeSession()),
        patch.object(actor_mod, "get_actor", return_value=dummy_actor),
    ):
        result = actor_mod.get_actor_short(token="fake-token")
    assert result == dummy_actor
    assert closed["flag"] is True


def test_prototype_fail_cleanup_uses_short_session_and_marks_failed():
    from app.core.actor import Actor
    from app.services import prototype_run_service

    fake_session = MagicMock()
    proto = MagicMock()
    proto.id = "prt_1"
    run = MagicMock()
    run.id = "prun_1"
    run.status = "running"
    fake_session.get.side_effect = [proto, run]
    fake_session.__enter__.return_value = fake_session
    actor = Actor(user_id="usr_1", tenant_id="ten_1", role="admin", email="a@b.c", name="A")

    with (
        patch.object(prototype_run_service, "Session", return_value=fake_session),
        patch.object(prototype_run_service, "fail_run") as fail_run,
    ):
        prototype_run_service.finalize_execution_failure(
            actor,
            "prt_1",
            "prun_1",
            stage=None,
            previous_page_count=0,
            error="连接关闭",
            trace={},
        )
    fail_run.assert_called_once()

    from app.api.routes import prototype_runs

    sig = inspect.signature(prototype_runs.execute_run)
    assert "session" not in sig.parameters, "原型流式执行路由不得长持 DB Session"
