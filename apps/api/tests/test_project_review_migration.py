"""历史 D 版基线在评审迁移中的凭据核验回归。"""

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


def _db_url(name: str) -> str:
    return BASE_URL.set(database=name).render_as_string(hide_password=False)


def _admin_connect():
    return psycopg.connect(
        host=BASE_URL.host,
        port=BASE_URL.port,
        user=BASE_URL.username,
        password=BASE_URL.password,
        dbname="postgres",
        autocommit=True,
    )


@pytest.fixture
def isolated_database():
    name = f"atomicreq_review_mig_{uuid.uuid4().hex[:10]}"
    with _admin_connect() as admin:
        admin.execute(cast(QueryNoTemplate, f'CREATE DATABASE "{name}"'))
    try:
        yield _db_url(name)
    finally:
        with _admin_connect() as admin:
            admin.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (name,),
            )
            admin.execute(cast(QueryNoTemplate, f'DROP DATABASE IF EXISTS "{name}"'))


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
    parsed = make_url(url)
    with psycopg.connect(
        host=parsed.host,
        port=parsed.port,
        user=parsed.username,
        password=parsed.password,
        dbname=parsed.database,
    ) as conn:
        conn.execute(cast(QueryNoTemplate, sql))
        conn.commit()


def _query(url: str, sql: str) -> list[tuple]:
    parsed = make_url(url)
    with psycopg.connect(
        host=parsed.host,
        port=parsed.port,
        user=parsed.username,
        password=parsed.password,
        dbname=parsed.database,
    ) as conn:
        return conn.execute(cast(QueryNoTemplate, sql)).fetchall()


def _seed_d_baselines(url: str) -> None:
    _exec(
        url,
        """
        INSERT INTO tenant (id, code, name, status, created_at)
        VALUES ('ten_r', 'review-mig', '评审迁移租户', 'active', '2026-01-01T00:00:00Z');
        INSERT INTO app_user (
            id, tenant_id, email, display_name, hashed_password, role, department,
            is_active, is_superuser, created_at
        ) VALUES
        ('usr_reviewer', 'ten_r', 'reviewer@mig.local', '真实组长', 'x',
         'reviewer', '产品部', true, false, '2026-01-01T00:00:00Z'),
        ('usr_bd', 'ten_r', 'bd@mig.local', '商务', 'x',
         'bd', '产品部', true, false, '2026-01-01T00:00:00Z');
        INSERT INTO project (id, tenant_id, code, name, status, stage, created_at, updated_at)
        VALUES ('prj_r', 'ten_r', 'P-REVIEW-MIG', '历史锁版项目', 'active', 'lead',
                '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z');
        INSERT INTO baseline (
            id, tenant_id, project_id, kind, version, snapshot, content_hash,
            approved_by, approved_at, effective_at, created_at
        ) VALUES
        ('bas_ok', 'ten_r', 'prj_r', 'D', 'v1',
         '{"schema":"atomicreq.baseline.v1","kind":"D","requirements":[],"total_hours":12.5}'::jsonb,
         'hash-ok', 'usr_reviewer', '2026-01-02T00:00:00Z',
         '2026-01-02T00:00:00Z', '2026-01-02T00:00:00Z'),
        ('bas_no', 'ten_r', 'prj_r', 'D', 'v2',
         '{"schema":"atomicreq.baseline.v1","kind":"D","requirements":[],"total_hours":20}'::jsonb,
         'hash-no', NULL, NULL, NULL, '2026-01-03T00:00:00Z'),
        ('bas_partial', 'ten_r', 'prj_r', 'D', 'v3',
         '{"schema":"atomicreq.baseline.v1","kind":"D","requirements":[],"total_hours":30}'::jsonb,
         'hash-partial', 'usr_bd', '2026-01-04T00:00:00Z',
         '2026-01-04T00:00:00Z', '2026-01-04T00:00:00Z'),
        ('bas_missing_audit', 'ten_r', 'prj_r', 'D', 'v4',
         '{"schema":"atomicreq.baseline.v1","kind":"D","requirements":[],"total_hours":40}'::jsonb,
         'hash-missing-audit', 'usr_reviewer', '2026-01-05T00:00:00Z',
         '2026-01-05T00:00:00Z', '2026-01-05T00:00:00Z'),
        ('bas_partial_time', 'ten_r', 'prj_r', 'D', 'v5',
         '{"schema":"atomicreq.baseline.v1","kind":"D","requirements":[],"total_hours":50}'::jsonb,
         'hash-partial-time', 'usr_reviewer', NULL,
         NULL, '2026-01-06T00:00:00Z');
        INSERT INTO audit_event (id, tenant_id, actor_id, role, at, object_type, object_id, action)
        VALUES
        ('aud_ok', 'ten_r', 'usr_reviewer', 'reviewer', '2026-01-02T00:00:00Z',
         'baseline', 'bas_ok', 'published'),
        ('aud_partial', 'ten_r', 'usr_bd', 'bd', '2026-01-04T00:00:00Z',
         'baseline', 'bas_partial', 'published'),
        ('aud_partial_time', 'ten_r', 'usr_reviewer', 'reviewer', '2026-01-06T00:00:00Z',
         'baseline', 'bas_partial_time', 'published');
        """,
    )


def _review_rows(url: str) -> dict[str, tuple]:
    return {
        row[0]: row[1:]
        for row in _query(
            url,
            "SELECT baseline_id, status, reviewed_by, approved_hash, total_hours_after, comment "
            "FROM project_review",
        )
    }


def test_only_verifiable_historical_approvals_are_unlocked(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", "d1e2f3a4b5c6")
    _seed_d_baselines(url)
    # Simulate an installation that already ran the old e2 backfill.
    _alembic(url, "upgrade", "e2f3a4b5c6d7")
    pre = _review_rows(url)
    assert pre["bas_no"][0] == "approved"
    assert pre["bas_partial"][0] == "approved"

    # New forward migration must correct the over-permissive old backfill.
    _alembic(url, "upgrade", "head")
    rows = _review_rows(url)
    assert rows["bas_ok"][0] == "approved"
    assert rows["bas_ok"][1] == "usr_reviewer"
    assert rows["bas_ok"][2] == "hash-ok"
    assert rows["bas_ok"][3] == 12.5
    assert "凭据已核验" in rows["bas_ok"][4]

    for baseline_id in ("bas_no", "bas_partial", "bas_missing_audit", "bas_partial_time"):
        status, reviewed_by, approved_hash, total_after, comment = rows[baseline_id]
        assert status == "pending_approval", (baseline_id, status)
        assert reviewed_by is None
        assert approved_hash is None
        assert total_after is None
        assert "待授权人员核准" in comment

    # Re-running the forward upgrade must not change the reclassification.
    before = rows
    _alembic(url, "upgrade", "head")
    assert _review_rows(url) == before
    assert _query(url, "SELECT count(*) FROM project_review")[0][0] == 5
