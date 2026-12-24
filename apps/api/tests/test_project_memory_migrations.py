"""项目记忆迁移回归：只在临时 PostgreSQL 库中运行。"""

import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import cast

import psycopg
import pytest
from psycopg.abc import QueryNoTemplate
from sqlalchemy.engine import make_url

API_DIR = Path(__file__).resolve().parents[1]
BASE_URL = make_url(os.environ["DATABASE_URL"])
PRE_MEMORY = "9c4e7b2d8a15"
MEMORY_REVISION = "a3f1c9d2b7e4"
BACKFILLED_PROJECTS = {
    "prj_pm_brief",
    "prj_pm_blank",
    "prj_pm_ws",
    "prj_pm_nocreator",
    "prj_pm_other",
}


def _db_url(name: str) -> str:
    return BASE_URL.set(database=name).render_as_string(hide_password=False)


def _role_url(name: str, role: str, password: str) -> str:
    return BASE_URL.set(database=name, username=role, password=password).render_as_string(
        hide_password=False
    )


def _connect(url: str):
    parsed = make_url(url)
    return psycopg.connect(
        host=parsed.host,
        port=parsed.port,
        user=parsed.username,
        password=parsed.password,
        dbname=parsed.database,
    )


def _admin_connect():
    return psycopg.connect(
        host=BASE_URL.host,
        port=BASE_URL.port,
        user=BASE_URL.username,
        password=BASE_URL.password,
        dbname="postgres",
        autocommit=True,
    )


def _admin_connect_db(name: str):
    return psycopg.connect(
        host=BASE_URL.host,
        port=BASE_URL.port,
        user=BASE_URL.username,
        password=BASE_URL.password,
        dbname=name,
        autocommit=True,
    )


def _drop_database(admin, name: str) -> None:
    admin.execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        "WHERE datname = %s AND pid <> pg_backend_pid()",
        (name,),
    )
    admin.execute(cast(QueryNoTemplate, f'DROP DATABASE IF EXISTS "{name}"'))


@pytest.fixture
def isolated_database():
    name = f"atomicreq_pmem_mig_{uuid.uuid4().hex[:10]}"
    with _admin_connect() as admin:
        admin.execute(cast(QueryNoTemplate, f'CREATE DATABASE "{name}"'))
    try:
        yield _db_url(name)
    finally:
        with _admin_connect() as admin:
            _drop_database(admin, name)


@pytest.fixture
def isolated_database_owned_by_role():
    """普通角色（非 superuser、无 BYPASSRLS）拥有库与表，复现 FORCE RLS 场景。"""
    name = f"atomicreq_pmem_role_{uuid.uuid4().hex[:10]}"
    role = f"pmem_role_{uuid.uuid4().hex[:10]}"
    password = uuid.uuid4().hex
    with _admin_connect() as admin:
        admin.execute(
            cast(
                QueryNoTemplate,
                f"CREATE ROLE \"{role}\" LOGIN PASSWORD '{password}' NOSUPERUSER NOBYPASSRLS",
            )
        )
        admin.execute(cast(QueryNoTemplate, f'CREATE DATABASE "{name}" OWNER "{role}"'))
    try:
        with _admin_connect_db(name) as admin:
            admin.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        yield _role_url(name, role, password), role
    finally:
        with _admin_connect() as admin:
            _drop_database(admin, name)
            admin.execute(cast(QueryNoTemplate, f'DROP ROLE IF EXISTS "{role}"'))


def _alembic(url: str, *args: str) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = url
    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=API_DIR,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=180,
    )


def _exec(url: str, sql: str) -> None:
    with _connect(url) as conn:
        conn.execute(cast(QueryNoTemplate, sql))
        conn.commit()


def _query(url: str, sql: str) -> list[tuple]:
    with _connect(url) as conn:
        return conn.execute(cast(QueryNoTemplate, sql)).fetchall()


def _seed_projects(url: str) -> None:
    # project / app_user 都开了 FORCE RLS：普通角色要先设置 app.tenant_id 才能写入。
    _exec(
        url,
        """
        INSERT INTO tenant (id, code, name, status, created_at) VALUES
        ('ten_pm', 'pm', '记忆迁移租户', 'active', '2026-01-01T00:00:00Z'),
        ('ten_pm_other', 'pm-other', '其他租户', 'active', '2026-01-01T00:00:00Z');
        SELECT set_config('app.tenant_id', 'ten_pm', true);
        INSERT INTO app_user (
            id, tenant_id, email, display_name, hashed_password, role,
            is_active, is_superuser, created_at
        ) VALUES
        ('usr_pm', 'ten_pm', '{{EMAIL_demo1}}', '创建人', 'x', 'pm', true, false,
         '2026-01-01T00:00:00Z');
        INSERT INTO project (
            id, tenant_id, code, name, initial_brief, created_by, status, stage,
            created_at, updated_at
        ) VALUES
        ('prj_pm_brief', 'ten_pm', 'P-PM-BRIEF', '订单中台', '给连锁门店做订单履约。',
         'usr_pm', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
        ('prj_pm_blank', 'ten_pm', 'P-PM-BLANK', '空描述项目', '   ',
         'usr_pm', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
        ('prj_pm_ws', 'ten_pm', 'P-PM-WS', E'\t 空白项目 \n', E'\n  描述\t ',
         'usr_pm', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'),
        ('prj_pm_nocreator', 'ten_pm', 'P-PM-NOCREATOR', '无创建人项目', NULL,
         NULL, 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');
        SELECT set_config('app.tenant_id', 'ten_pm_other', true);
        INSERT INTO app_user (
            id, tenant_id, email, display_name, hashed_password, role,
            is_active, is_superuser, created_at
        ) VALUES
        ('usr_other', 'ten_pm_other', '{{EMAIL_demo2}}', '他人', 'x', 'pm', true, false,
         '2026-01-01T00:00:00Z');
        INSERT INTO project (
            id, tenant_id, code, name, initial_brief, created_by, status, stage,
            created_at, updated_at
        ) VALUES
        ('prj_pm_other', 'ten_pm_other', 'P-PM-OTHER', '别家项目', NULL,
         'usr_other', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');
        """,
    )


def _memory_rows(url: str) -> dict[str, tuple]:
    rows = _query(
        url,
        "SELECT project_id, tenant_id, category, content, status, source, "
        "source_ref, confirmed_by FROM project_memory",
    )
    # dict 会吞掉重复行；先断言每个项目只有一行，回填 replay 才能发现重复写入。
    assert len(rows) == len({row[0] for row in rows}), "每个项目只应有一行档案记忆"
    return {row[0]: row[1:] for row in rows}


def test_upgrade_backfills_every_existing_project_with_one_active_fact(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", PRE_MEMORY)
    _seed_projects(url)
    _alembic(url, "upgrade", MEMORY_REVISION)

    rows = _memory_rows(url)
    assert set(rows) == BACKFILLED_PROJECTS
    tenant_id, category, content, status, source, source_ref, confirmed_by = rows["prj_pm_brief"]
    assert tenant_id == "ten_pm"
    assert category == "fact"
    assert content == "项目名称：订单中台\n业务描述：给连锁门店做订单履约。"
    assert status == "active"
    assert source == "system"
    assert source_ref == {"kind": "project_profile"}
    assert confirmed_by == "usr_pm"

    blank = rows["prj_pm_blank"]
    assert blank[2] == "项目名称：空描述项目"
    assert blank[6] == "usr_pm"
    # 首尾空白按 Python strip() 全去掉，与建项目时的文案一致（不是只去空格）。
    assert rows["prj_pm_ws"][2] == "项目名称：空白项目\n业务描述：描述"

    # 没有创建人的存量项目：不伪造 confirmed_by / confirmed_at。
    no_creator = rows["prj_pm_nocreator"]
    assert no_creator[2] == "项目名称：无创建人项目"
    assert no_creator[6] is None
    assert _query(
        url,
        "SELECT confirmed_at FROM project_memory WHERE project_id = 'prj_pm_nocreator'",
    ) == [(None,)]

    # 回填是迁移行为，不是某个用户的操作：不得伪造 audit_event。
    assert _query(url, "SELECT count(*) FROM audit_event WHERE object_type = 'project_memory'") == [
        (0,)
    ]
    # 每个项目一行，且 id 形如 pmem_ + 24 位小写十六进制。
    ids = _query(url, "SELECT id FROM project_memory")
    assert len(ids) == 5
    assert all(len(row[0]) == len("pmem_") + 24 and row[0].startswith("pmem_") for row in ids)


def test_replay_after_downgrade_keeps_one_row_per_project(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", PRE_MEMORY)
    _seed_projects(url)
    _alembic(url, "upgrade", MEMORY_REVISION)
    first = _memory_rows(url)

    # 降级后再升级，每个项目仍只有一行，不会叠加。
    _alembic(url, "downgrade", PRE_MEMORY)
    _alembic(url, "upgrade", MEMORY_REVISION)
    assert set(_memory_rows(url)) == set(first)
    assert _query(url, "SELECT count(*) FROM project_memory") == [(5,)]


def test_downgrade_drops_table_and_rls_policy_then_upgrade_restores(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", PRE_MEMORY)
    _seed_projects(url)
    _alembic(url, "upgrade", MEMORY_REVISION)
    assert _query(
        url,
        "SELECT count(*) FROM pg_policies WHERE tablename = 'project_memory'",
    ) == [(1,)]

    _alembic(url, "downgrade", PRE_MEMORY)
    assert _query(
        url,
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'project_memory'",
    ) == [(0,)]
    assert _query(
        url,
        "SELECT count(*) FROM pg_policies WHERE tablename = 'project_memory'",
    ) == [(0,)]

    _alembic(url, "upgrade", MEMORY_REVISION)
    assert len(_memory_rows(url)) == 5


def test_backfill_content_matches_service_wording(isolated_database):
    """迁移回填与建项目初始化必须写同一句文案，否则旧项目与新项目会分叉。"""
    from app.models import Project
    from app.services.project_memory_pipeline import project_profile_content

    # 不入库的纯对象：只借 Project 的字段形状，验证文案。
    brief_project = Project(
        tenant_id="ten_pm",
        code="P-BRIEF",
        name="订单中台",
        initial_brief="给连锁门店做订单履约。",
    )
    blank_project = Project(
        tenant_id="ten_pm", code="P-BLANK", name="空描述项目", initial_brief="   "
    )
    whitespace_project = Project(
        tenant_id="ten_pm",
        code="P-WS",
        name="\t 空白项目 \n",
        initial_brief="\n  描述\t ",
    )

    assert project_profile_content(brief_project) == (
        "项目名称：订单中台\n业务描述：给连锁门店做订单履约。"
    )
    assert project_profile_content(blank_project) == "项目名称：空描述项目"
    assert project_profile_content(whitespace_project) == "项目名称：空白项目\n业务描述：描述"

    url = isolated_database
    _alembic(url, "upgrade", PRE_MEMORY)
    _seed_projects(url)
    _alembic(url, "upgrade", MEMORY_REVISION)
    rows = _memory_rows(url)
    assert rows["prj_pm_brief"][2] == project_profile_content(brief_project)
    assert rows["prj_pm_blank"][2] == project_profile_content(blank_project)
    assert rows["prj_pm_ws"][2] == project_profile_content(whitespace_project)


def test_timestamps_are_timezone_aware_like_create_all(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", MEMORY_REVISION)
    data_types = dict(
        _query(
            url,
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name = 'project_memory' "
            "AND column_name IN ('confirmed_at', 'created_at', 'updated_at')",
        )
    )
    assert data_types == {
        "confirmed_at": "timestamp with time zone",
        "created_at": "timestamp with time zone",
        "updated_at": "timestamp with time zone",
    }


def test_only_query_backed_indexes_are_created(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", MEMORY_REVISION)
    names = {
        row[0]
        for row in _query(
            url,
            "SELECT indexname FROM pg_indexes WHERE tablename = 'project_memory'",
        )
    }
    assert names == {
        "project_memory_pkey",
        "ix_project_memory_tenant_id",
        "ix_project_memory_project_status",
        "uq_project_memory_profile",
    }


def test_profile_unique_index_blocks_duplicate_profile_rows(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", PRE_MEMORY)
    _seed_projects(url)
    _alembic(url, "upgrade", MEMORY_REVISION)

    with _connect(url) as conn:
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute(
                cast(
                    QueryNoTemplate,
                    """
                    INSERT INTO project_memory (
                        id, tenant_id, project_id, category, content, status,
                        source, source_ref, created_at, updated_at
                    ) VALUES (
                        'pmem_duplicate', 'ten_pm', 'prj_pm_brief', 'fact', '重复行',
                        'active', 'system', '{"kind": "project_profile"}'::jsonb, now(), now()
                    )
                    """,
                )
            )


def test_v2_backfill_sets_title_and_scope_key_without_bypass_rls(
    isolated_database_owned_by_role,
):
    """v2 迁移回填 title/scope_key 必须逐租户穿透 FORCE RLS，普通角色也要真命中。"""
    url, role = isolated_database_owned_by_role
    with _connect(url) as conn:
        flags = conn.execute(
            cast(
                QueryNoTemplate,
                "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = %s",
            ),
            (role,),
        ).fetchone()
    assert flags == (False, False)

    _alembic(url, "upgrade", PRE_MEMORY)
    _seed_projects(url)
    _alembic(url, "upgrade", "head")

    admin_url = BASE_URL.set(database=make_url(url).database).render_as_string(hide_password=False)
    rows = _query(
        admin_url,
        "SELECT project_id, title, scope_key, status, source, source_ref FROM project_memory",
    )
    by_project = {row[0]: row[1:] for row in rows}
    assert set(by_project) == BACKFILLED_PROJECTS
    for project_id, (title, scope_key, _status, source, source_ref) in by_project.items():
        assert title, f"{project_id} 的 title 必须已回填"
        assert len(title) <= 80
        if source == "system" and (source_ref or {}).get("kind") == "project_profile":
            assert scope_key == "profile:project", project_id


def test_upgrade_backfills_without_bypass_rls_privilege(isolated_database_owned_by_role):
    url, role = isolated_database_owned_by_role
    with _connect(url) as conn:
        flags = conn.execute(
            cast(
                QueryNoTemplate,
                "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = %s",
            ),
            (role,),
        ).fetchone()
    assert flags == (False, False)

    _alembic(url, "upgrade", PRE_MEMORY)
    _seed_projects(url)
    _alembic(url, "upgrade", MEMORY_REVISION)

    # 迁移角色不能绕过 FORCE RLS；没有逐租户设置 app.tenant_id 时这里只会补 0 行。
    # 断言用管理员连接读，避免 project_memory 的 RLS 再次挡住查询。
    admin_url = BASE_URL.set(database=make_url(url).database).render_as_string(hide_password=False)
    assert set(_memory_rows(admin_url)) == BACKFILLED_PROJECTS
