"""分阶段历史部门迁移回归：只在临时 PostgreSQL 库中运行。"""

# ruff: noqa: E501  # SQL fixtures stay readable as VALUES rows

import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import cast

import psycopg
import pytest
from app.core.actor import Actor
from app.models import AppUser
from app.schemas.capability import AssemblyIntent, AssemblyRunCreate
from app.services import project_service
from app.services.agent_assembly_proposal import create_run_and_propose
from fastapi import HTTPException
from psycopg.abc import QueryNoTemplate
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlmodel import Session, select

API_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = API_DIR.parents[1]
OLD_D0C4ABE = "d0c4abe02b212585bb26a87067f255d852325ee8"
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
def old_d0c4abe_worktree(tmp_path):
    worktree = tmp_path / "d0c4abe"
    subprocess.run(
        ["git", "worktree", "add", "--detach", str(worktree), OLD_D0C4ABE],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    try:
        yield worktree
    finally:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(worktree)],
            cwd=REPO_ROOT,
            check=False,
            capture_output=True,
            text=True,
        )


@pytest.fixture
def isolated_database():
    name = f"atomicreq_mig_{uuid.uuid4().hex[:10]}"
    with _admin_connect() as admin:
        admin.execute(cast(QueryNoTemplate, f'CREATE DATABASE "{name}"'))
    url = _db_url(name)
    try:
        yield url
    finally:
        with _admin_connect() as admin:
            admin.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (name,),
            )
            admin.execute(cast(QueryNoTemplate, f'DROP DATABASE IF EXISTS "{name}"'))


def _alembic(url: str, *args: str, cwd: Path = API_DIR) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = url
    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=cwd,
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


def _departments(url: str) -> dict[str, str | None]:
    return {row[0]: row[1] for row in _query(url, "SELECT id, department FROM project")}


def _visible_codes(url: str, actor: Actor, *, unassigned: bool = False) -> set[str]:
    engine = create_engine(url)
    try:
        with Session(engine) as session:
            _, items, _ = project_service.list_project_summaries(
                session,
                actor=actor,
                limit=100,
                include_archived=True,
                unassigned=unassigned,
            )
            return {item["code"] for item in items}
    finally:
        engine.dispose()


def _seed_pending_samples(url: str) -> None:
    _exec(
        url,
        """
        INSERT INTO tenant (id, code, name, status, created_at) VALUES
        ('ten_s3', 's3', '三问题租户', 'active', '2026-01-01T00:00:00Z'),
        ('ten_other', 'other', '其他租户', 'active', '2026-01-01T00:00:00Z');
        INSERT INTO app_user (id, tenant_id, email, display_name, hashed_password, role, department, is_active, is_superuser, created_at) VALUES
        ('usr_old', 'ten_s3', 'old@s3', 'Old Owner', 'x', 'bd', 'Old', true, false, '2026-01-01T00:00:00Z'),
        ('usr_new', 'ten_s3', 'new@s3', 'New Owner', 'x', 'pm', 'New', true, false, '2026-01-01T00:00:00Z'),
        ('usr_owner_a', 'ten_s3', 'owner-a@s3', 'Owner A', 'x', 'pm', 'A', true, false, '2026-01-01T00:00:00Z'),
        ('usr_creator_b', 'ten_s3', 'creator-b@s3', 'Creator B', 'x', 'bd', 'B', true, false, '2026-01-01T00:00:00Z'),
        ('usr_empty', 'ten_s3', 'empty@s3', 'Owner Empty', 'x', 'bd', NULL, true, false, '2026-01-01T00:00:00Z');
        INSERT INTO project (id, tenant_id, code, name, owner_id, status, stage, created_at, updated_at, department) VALUES
        ('prj_bad', 'ten_s3', 'P-BAD', '转交旧部门', 'usr_old', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL),
        ('prj_owner', 'ten_s3', 'P-OWNER', '负责人部门', 'usr_owner_a', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL),
        ('prj_creator', 'ten_s3', 'P-CREATOR', '可信创建人部门', 'usr_empty', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL),
        ('prj_explicit', 'ten_s3', 'P-EXPLICIT', '人工指定', 'usr_owner_a', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', 'C'),
        ('prj_none', 'ten_s3', 'P-NONE', '无法归属', 'usr_empty', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL),
        ('prj_clear', 'ten_s3', 'P-CLEAR', '人工清空', 'usr_new', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL),
        ('prj_cross', 'ten_s3', 'P-CROSS', '跨租户审计', 'usr_empty', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', 'Old'),
        ('prj_new', 'ten_s3', 'P-NEW', '现负责人新部门', 'usr_new', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL);
        INSERT INTO audit_event (id, tenant_id, actor_id, role, at, object_type, object_id, action) VALUES
        ('aud_creator_b', 'ten_s3', 'usr_creator_b', 'bd', '2026-01-01T00:00:00Z', 'project', 'prj_creator', 'created');
        INSERT INTO audit_event (id, tenant_id, actor_id, role, at, object_type, object_id, action, before, after) VALUES
        ('aud_explicit_c', 'ten_s3', 'usr_owner_a', 'pm', '2026-01-02T00:00:00Z', 'project', 'prj_explicit', 'updated', '{"department":null}'::jsonb, '{"department":"C"}'::jsonb),
        ('aud_clear', 'ten_s3', 'usr_new', 'pm', '2026-01-02T00:00:00Z', 'project', 'prj_clear', 'updated', '{"department":"Manual"}'::jsonb, '{"department":null}'::jsonb),
        ('aud_cross_tenant', 'ten_other', 'usr_x', 'pm', '2026-01-02T00:00:00Z', 'project', 'prj_cross', 'updated', '{"department":null}'::jsonb, '{"department":"Manual"}'::jsonb);
        """,
    )


def _seed_existing_samples(url: str) -> None:
    _exec(
        url,
        """
        INSERT INTO tenant (id, code, name, status, created_at) VALUES
        ('ten_x', 'x', '已迁移租户', 'active', '2026-01-01T00:00:00Z'),
        ('ten_other', 'other', '其他租户', 'active', '2026-01-01T00:00:00Z');
        INSERT INTO app_user (id, tenant_id, email, display_name, hashed_password, role, department, is_active, is_superuser, created_at) VALUES
        ('usr_new', 'ten_x', 'new@x', 'New Owner', 'x', 'pm', 'New', true, false, '2026-01-01T00:00:00Z'),
        ('usr_owner_a', 'ten_x', 'owner-a@x', 'Owner A', 'x', 'pm', 'A', true, false, '2026-01-01T00:00:00Z'),
        ('usr_empty', 'ten_x', 'empty@x', 'Owner Empty', 'x', 'bd', NULL, true, false, '2026-01-01T00:00:00Z');
        INSERT INTO project (id, tenant_id, code, name, owner_id, status, stage, created_at, updated_at, created_by, department) VALUES
        ('prj_clear', 'ten_x', 'P-CLEAR', '人工清空被旧迁移覆盖', 'usr_new', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL, 'New'),
        ('prj_cross', 'ten_x', 'P-CROSS', '跨租户审计', 'usr_empty', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL, 'Old'),
        ('prj_replay', 'ten_x', 'P-REPLAY', '重放样本', 'usr_new', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL, 'Old'),
        ('prj_explicit', 'ten_x', 'P-EXPLICIT', '人工指定', 'usr_owner_a', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL, 'C'),
        ('prj_new', 'ten_x', 'P-NEW', '现负责人新部门', 'usr_new', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL, 'New'),
        ('prj_owner', 'ten_x', 'P-OWNER', '负责人部门', 'usr_owner_a', 'active', 'lead', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z', NULL, 'A');
        INSERT INTO audit_event (id, tenant_id, actor_id, role, at, object_type, object_id, action, before, after) VALUES
        ('aud_clear', 'ten_x', 'usr_new', 'pm', '2026-01-02T00:00:00Z', 'project', 'prj_clear', 'updated', '{"department":"Manual"}'::jsonb, '{"department":null}'::jsonb),
        ('aud_explicit_c', 'ten_x', 'usr_owner_a', 'pm', '2026-01-02T00:00:00Z', 'project', 'prj_explicit', 'updated', '{"department":null}'::jsonb, '{"department":"C"}'::jsonb),
        ('aud_cross_tenant', 'ten_other', 'usr_x', 'pm', '2026-01-02T00:00:00Z', 'project', 'prj_cross', 'updated', '{"department":null}'::jsonb, '{"department":"Manual"}'::jsonb);
        """,
    )


def test_pending_upgrade_respects_explicit_clear_and_cross_tenant_audit(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", "f1a2b3c4d5e6")
    _seed_pending_samples(url)
    _alembic(url, "upgrade", "a2b3c4d5e6f7")
    _exec(
        url,
        """
        UPDATE project SET owner_id = 'usr_empty' WHERE id = 'prj_bad';
        INSERT INTO audit_event (id, tenant_id, actor_id, role, at, object_type, object_id, action, before, after) VALUES
        ('aud_transfer', 'ten_s3', 'usr_owner_a', 'pm', '2026-02-01T00:00:00Z', 'project', 'prj_bad', 'updated', '{"owner_id":"usr_old"}'::jsonb, '{"owner_id":"usr_empty"}'::jsonb);
        """,
    )
    _alembic(url, "upgrade", "head")

    assert _departments(url) == {
        "prj_bad": None,
        "prj_clear": None,
        "prj_creator": "B",
        "prj_cross": None,
        "prj_explicit": "C",
        "prj_new": "New",
        "prj_none": None,
        "prj_owner": "A",
    }
    new_pm = Actor(user_id="usr_new", tenant_id="ten_s3", role="pm", department="New")
    old_pm = Actor(user_id="usr_old", tenant_id="ten_s3", role="pm", department="Old")
    admin = Actor(user_id="usr_admin", tenant_id="ten_s3", role="admin")
    assert _visible_codes(url, new_pm) == {"P-NEW"}
    assert _visible_codes(url, old_pm) == set()
    assert _visible_codes(url, admin, unassigned=True) == {
        "P-BAD",
        "P-CLEAR",
        "P-CROSS",
        "P-NONE",
    }
    corrections = {
        row[0]
        for row in _query(
            url,
            "SELECT object_id FROM audit_event WHERE action = 'department_reassigned'",
        )
    }
    assert corrections == {"prj_cross"}
    assert (
        _query(
            url,
            "SELECT count(*) FROM audit_event WHERE action = 'department_reassigned' "
            "AND object_id = 'prj_clear'",
        )[0][0]
        == 0
    )


def test_existing_upgrade_and_replay_are_stable(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", "c4d5e6f7a8b9")
    _seed_existing_samples(url)
    _alembic(url, "upgrade", "d5e6f7a8b9c0")

    expected = {
        "prj_clear": None,
        "prj_cross": None,
        "prj_explicit": "C",
        "prj_new": "New",
        "prj_owner": "A",
        "prj_replay": None,
    }
    assert _departments(url) == expected
    first_audits = _query(
        url,
        "SELECT object_id, before->>'department', after->>'department' "
        "FROM audit_event WHERE action = 'department_reassigned' ORDER BY object_id",
    )
    assert first_audits == [
        ("prj_clear", "New", None),
        ("prj_cross", "Old", None),
        ("prj_replay", "Old", None),
    ]
    _alembic(url, "upgrade", "head")
    new_pm = Actor(user_id="usr_new", tenant_id="ten_x", role="pm", department="New")
    admin = Actor(user_id="usr_admin", tenant_id="ten_x", role="admin")
    assert _visible_codes(url, new_pm) == {"P-NEW"}
    assert _visible_codes(url, admin, unassigned=True) == {
        "P-CLEAR",
        "P-CROSS",
        "P-REPLAY",
    }

    _alembic(url, "downgrade", "c4d5e6f7a8b9")
    _alembic(url, "upgrade", "d5e6f7a8b9c0")

    assert _departments(url) == expected
    assert (
        _query(
            url,
            "SELECT object_id, before->>'department', after->>'department' "
            "FROM audit_event WHERE action = 'department_reassigned' ORDER BY object_id",
        )
        == first_audits
    )
    _alembic(url, "upgrade", "head")
    assert _visible_codes(url, new_pm) == {"P-NEW"}
    assert _visible_codes(url, admin, unassigned=True) == {
        "P-CLEAR",
        "P-CROSS",
        "P-REPLAY",
    }


def test_old_d5_database_forward_fixes_on_normal_upgrade(isolated_database, old_d0c4abe_worktree):
    url = isolated_database
    old_api = old_d0c4abe_worktree / "apps" / "api"

    # Build the state described by Codex: real old d0c4abe migrations, six
    # synthetic projects, then the old d5.
    _alembic(url, "upgrade", "c4d5e6f7a8b9", cwd=old_api)
    _seed_existing_samples(url)
    _alembic(url, "upgrade", "d5e6f7a8b9c0", cwd=old_api)

    assert _departments(url) == {
        "prj_clear": "New",
        "prj_cross": "Old",
        "prj_explicit": "C",
        "prj_new": "New",
        "prj_owner": "A",
        "prj_replay": None,
    }
    old_audits = _query(
        url,
        "SELECT object_id, before->>'department', after->>'department' "
        "FROM audit_event WHERE action = 'department_reassigned' ORDER BY object_id",
    )
    assert old_audits == [("prj_replay", "Old", None)]

    # Normal deployment: only switch source tree, then upgrade head. No
    # downgrade/replay trick is used.
    _alembic(url, "upgrade", "head")
    expected = {
        "prj_clear": None,
        "prj_cross": None,
        "prj_explicit": "C",
        "prj_new": "New",
        "prj_owner": "A",
        "prj_replay": None,
    }
    assert _departments(url) == expected
    first_audits = _query(
        url,
        "SELECT object_id, before->>'department', after->>'department' "
        "FROM audit_event WHERE action = 'department_reassigned' ORDER BY object_id",
    )
    assert first_audits == [
        ("prj_clear", "New", None),
        ("prj_cross", "Old", None),
        ("prj_replay", "Old", None),
    ]

    new_pm = Actor(user_id="usr_new", tenant_id="ten_x", role="pm", department="New")
    old_pm = Actor(user_id="usr_empty", tenant_id="ten_x", role="pm", department="Old")
    admin = Actor(user_id="usr_admin", tenant_id="ten_x", role="admin")
    expected_unassigned = {"P-CLEAR", "P-CROSS", "P-REPLAY"}
    assert _visible_codes(url, new_pm) == {"P-NEW"}
    assert _visible_codes(url, old_pm) == set()
    assert _visible_codes(url, admin, unassigned=True) == expected_unassigned

    # A second normal `upgrade head` must be a no-op for data and audits.
    _alembic(url, "upgrade", "head")
    assert _departments(url) == expected
    assert (
        _query(
            url,
            "SELECT object_id, before->>'department', after->>'department' "
            "FROM audit_event WHERE action = 'department_reassigned' ORDER BY object_id",
        )
        == first_audits
    )
    assert _visible_codes(url, new_pm) == {"P-NEW"}
    assert _visible_codes(url, admin, unassigned=True) == expected_unassigned


def _seed_review_conflict(url: str, *, two_reviews: bool) -> None:
    review_rows = (
        "('ten_review','arev_approve','acand_review','usr_review','approve','{}','{}','2026-01-01T01:00:00Z'),"
        "('ten_review','arev_reject','acand_review','usr_review','reject','{}','{}','2026-01-01T02:00:00Z')"
        if two_reviews
        else "('ten_review','arev_reject','acand_review','usr_review','reject','{}','{}','2026-01-01T02:00:00Z')"
    )
    _exec(
        url,
        f"""
        INSERT INTO tenant (id, code, name, status, created_at) VALUES
        ('ten_review','review','审核迁移','active','2026-01-01T00:00:00Z');
        INSERT INTO app_user (id, tenant_id, email, display_name, hashed_password, role, is_active, is_superuser, created_at) VALUES
        ('usr_review','ten_review','review@test.local','Review','x','admin',true,false,'2026-01-01T00:00:00Z');
        INSERT INTO project (id, tenant_id, code, name, stage, status, created_at, updated_at) VALUES
        ('prj_review','ten_review','P-REVIEW','审核迁移项目','lead','active','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z');
        INSERT INTO capability_template (tenant_id,id,code,name,action_key,category,status,version,module_path,object_schema,role_schema,terminal_schema,config_schema,default_config,acceptance_template,estimate_model,rule_slots,process_slots,intent_patterns,examples,created_at,updated_at) VALUES
        ('ten_review','ctmpl_review','CAP-REVIEW','审核能力','notify','general','active','1.0.0','通用/能力模板','{{}}','{{}}','{{}}','{{}}','{{}}','[]','{{}}','[]','[]','[]','[]','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z');
        INSERT INTO atom (tenant_id,id,code,name,aliases,module_path,status,tags,reuse_scope,stability,complexity,quality_score,created_at,updated_at) VALUES
        ('ten_review','atm_review','ATM-REVIEW','审核原子','[]','通用/测试','published','[]','generic','stable','simple',0,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z');
        INSERT INTO atom_version (tenant_id,id,atom_id,semver,status,statement,scope,content,rules,exclusions,estimate,acceptance,content_hash,created_at) VALUES
        ('ten_review','atv_review','atm_review','1.0.0','published','审核原子','{{}}','{{}}','[]','[]','{{}}','[]','hash-review','2026-01-01T00:00:00Z');
        INSERT INTO agent_assembly_run (tenant_id,id,project_id,actor_id,input_text,intent,status,created_at,updated_at) VALUES
        ('ten_review','arun_review','prj_review','usr_review','审核测试','{{"action":"notify","object":"客户"}}','approved','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z');
        INSERT INTO agent_assembly_candidate (tenant_id,id,run_id,template_id,template_version,object_type,proposed_config,rule_refs,process_refs,missing_slots,reasons,alternatives,confidence,score,status,created_at,updated_at) VALUES
        ('ten_review','acand_review','arun_review','ctmpl_review','1.0.0','客户','{{}}','[]','[]','[]','[]','[]',0.9,1,'approved','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z');
        INSERT INTO agent_assembly_review (tenant_id,id,candidate_id,reviewer_id,decision,before,after,created_at) VALUES
        {review_rows};
        INSERT INTO project_requirement (tenant_id,id,project_id,code,name,atom_version_id,variant_config,status,priority,project_rules,exclusions,acceptance_overrides,estimate,created_at,updated_at,process_refs,source,assembly_run_id,assembly_candidate_id) VALUES
        ('ten_review','preq_review','prj_review','REQ-REVIEW','审核迁移需求','atv_review','{{}}','included','P1','[]','[]','[]','{{}}','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z','[]','agent','arun_review','acand_review');
        """,
    )


def test_f7_archives_duplicate_decisions_and_a8_reconciles(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", "e6f7a8b9c0d1")
    _seed_review_conflict(url, two_reviews=True)
    _alembic(url, "upgrade", "head")

    assert _query(
        url, "SELECT decision FROM agent_assembly_review WHERE candidate_id='acand_review'"
    ) == [("approve",)]
    assert _query(url, "SELECT status FROM agent_assembly_candidate WHERE id='acand_review'") == [
        ("approved",)
    ]
    assert _query(url, "SELECT status FROM agent_assembly_run WHERE id='arun_review'") == [
        ("approved",)
    ]
    assert _query(
        url,
        "SELECT count(*) FROM project_requirement WHERE assembly_candidate_id='acand_review'",
    ) == [(1,)]
    assert _query(
        url,
        "SELECT action, count(*) FROM audit_event WHERE object_id='acand_review' "
        "AND action IN ('review_conflict_archived','review_conflict_resolved') "
        "GROUP BY action ORDER BY action",
    ) == [("review_conflict_archived", 2), ("review_conflict_resolved", 1)]
    assert _query(url, "SELECT count(*) FROM agent_assembly_run WHERE request_intent IS NULL") == [
        (0,)
    ]


def test_a8_reconciles_database_already_at_f7(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", "f7a8b9c0d1e2")
    _seed_review_conflict(url, two_reviews=False)
    _alembic(url, "upgrade", "head")

    assert _query(
        url, "SELECT decision FROM agent_assembly_review WHERE candidate_id='acand_review'"
    ) == [("approve",)]
    assert _query(url, "SELECT status FROM agent_assembly_candidate WHERE id='acand_review'") == [
        ("approved",)
    ]
    assert _query(
        url,
        "SELECT count(*) FROM audit_event WHERE object_id='acand_review' "
        "AND action='review_conflict_resolved'",
    ) == [(1,)]
    # The duplicate decision deleted by the already-applied old f7 is not
    # recoverable; the migration records only the surviving decision.
    assert _query(url, "SELECT count(*) FROM agent_assembly_run WHERE request_intent IS NULL") == [
        (0,)
    ]


def test_legacy_supplemented_request_replays_after_migration(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", "f7a8b9c0d1e2")
    _seed_review_conflict(url, two_reviews=False)
    # State produced by the old 91432d3 API after slot supplementation: the
    # run.intent already carries permissions/rules/fields, and f7 has no
    # request_intent column yet.
    _exec(
        url,
        """
        UPDATE agent_assembly_run
        SET input_text = '客户要新增商品',
            idempotency_key = 'legacy-supplement-key',
            intent = '{"action":"create","object":"商品","config":{"object":"商品","fields":["名称","价格"]},"permissions":["product:create"],"rules":["fixed"],"role":null,"terminal":null,"module":null}'::jsonb
        WHERE id = 'arun_review'
        """,
    )
    _alembic(url, "upgrade", "head")
    assert _query(
        url,
        "SELECT request_intent_known FROM agent_assembly_run WHERE id='arun_review'",
    ) == [(False,)]

    engine = create_engine(url)
    try:
        with Session(engine) as session:
            admin = session.exec(select(AppUser).where(AppUser.email == "review@test.local")).one()
            actor = Actor(user_id=admin.id, tenant_id=admin.tenant_id, role="admin")
            result = create_run_and_propose(
                session,
                actor,
                AssemblyRunCreate(
                    project_id="prj_review",
                    text="客户要新增商品",
                    idempotency_key="legacy-supplement-key",
                ),
            )
    finally:
        engine.dispose()

    assert result["run"]["id"] == "arun_review"
    assert _query(
        url,
        "SELECT count(*) FROM agent_assembly_run WHERE idempotency_key='legacy-supplement-key'",
    ) == [(1,)]
    assert _query(
        url,
        "SELECT count(*) FROM project_requirement WHERE assembly_candidate_id='acand_review'",
    ) == [(1,)]


def test_legacy_explicit_action_change_is_rejected_after_migration(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", "f7a8b9c0d1e2")
    _seed_review_conflict(url, two_reviews=False)
    _exec(
        url,
        """
        UPDATE agent_assembly_run
        SET input_text = '客户要通知客户',
            idempotency_key = 'legacy-action-change-key',
            intent = '{"action":"create","object":"商品","config":{"object":"商品"},"permissions":[],"rules":[],"role":null,"terminal":null,"module":null}'::jsonb
        WHERE id = 'arun_review'
        """,
    )
    _alembic(url, "upgrade", "head")
    assert _query(
        url,
        "SELECT request_intent_known FROM agent_assembly_run WHERE id='arun_review'",
    ) == [(False,)]

    engine = create_engine(url)
    try:
        with Session(engine) as session:
            admin = session.exec(select(AppUser).where(AppUser.email == "review@test.local")).one()
            actor = Actor(user_id=admin.id, tenant_id=admin.tenant_id, role="admin")
            with pytest.raises(HTTPException) as excinfo:
                create_run_and_propose(
                    session,
                    actor,
                    AssemblyRunCreate(
                        project_id="prj_review",
                        text="客户要通知客户",
                        idempotency_key="legacy-action-change-key",
                    ),
                )
    finally:
        engine.dispose()
    assert excinfo.value.status_code == 409


def test_legacy_module_is_compared_after_migration(isolated_database):
    url = isolated_database
    _alembic(url, "upgrade", "f7a8b9c0d1e2")
    _seed_review_conflict(url, two_reviews=False)
    _exec(
        url,
        """
        UPDATE agent_assembly_run
        SET input_text = '客户要新增商品',
            idempotency_key = 'legacy-module-key',
            intent = '{"action":"create","object":"商品","module":"销售管理","config":{"object":"商品"},"permissions":[],"rules":[],"role":null,"terminal":null,"text":null}'::jsonb
        WHERE id = 'arun_review'
        """,
    )
    _alembic(url, "upgrade", "head")
    assert _query(
        url,
        "SELECT request_intent_known FROM agent_assembly_run WHERE id='arun_review'",
    ) == [(False,)]

    engine = create_engine(url)
    try:
        with Session(engine) as session:
            admin = session.exec(select(AppUser).where(AppUser.email == "review@test.local")).one()
            actor = Actor(user_id=admin.id, tenant_id=admin.tenant_id, role="admin")
            with pytest.raises(HTTPException) as excinfo:
                create_run_and_propose(
                    session,
                    actor,
                    AssemblyRunCreate(
                        project_id="prj_review",
                        text="客户要新增商品",
                        idempotency_key="legacy-module-key",
                    ),
                )
            assert excinfo.value.status_code == 409
            same = create_run_and_propose(
                session,
                actor,
                AssemblyRunCreate(
                    project_id="prj_review",
                    text="客户要新增商品",
                    idempotency_key="legacy-module-key",
                    intent=AssemblyIntent(
                        action="create",
                        object="商品",
                        module="销售管理",
                        config={"object": "商品"},
                        permissions=[],
                        rules=[],
                        role=None,
                        terminal=None,
                    ),
                ),
            )
            assert same["run"]["id"] == "arun_review"
    finally:
        engine.dispose()
