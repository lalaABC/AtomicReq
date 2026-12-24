"""项目记忆：建项目即初始化、读写接口与租户隔离。"""

import os
import subprocess
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest
from app.cli.ingest_corpus_helpers import ensure_project
from app.core.actor import ROLE_ADMIN, Actor
from app.core.config import settings
from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import AppUser, AuditEvent, Project, ProjectMemory, Tenant
from app.services import audit_service, closure_review_service
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from app.services.project_memory_pipeline import initialize_project_memory
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlmodel import Session, col, select

PASSWORD = "{{SECRET_g5nnj4hr}}"
API_DIR = Path(__file__).resolve().parents[1]


def _default_tenant(session: Session) -> Tenant:
    tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
    assert tenant is not None
    return tenant


def _actor(session: Session, tenant_id: str, email: str) -> Actor:
    user = session.exec(select(AppUser).where(AppUser.email == email)).one()
    return Actor(user_id=user.id, tenant_id=tenant_id, role="pm")


@contextmanager
def _as_user(email: str, tenant_code: str = "default"):
    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/v1/auth/login",
            json={"tenant_code": tenant_code, "email": email, "password": PASSWORD},
        )
        assert response.status_code == 200, response.text
        token = response.json()["access_token"]
        test_client.headers.update({"Authorization": f"Bearer {token}"})
        yield test_client


def test_create_project_writes_one_active_profile_fact(client):
    created = client.post(
        "/api/v1/projects",
        json={
            "code": "P-MEM-001",
            "name": "门店补货",
            "initial_brief": "门店要能一键向总部补货。",
        },
    )
    assert created.status_code == 200, created.text
    project_id = created.json()["id"]

    memory = client.get(f"/api/v1/projects/{project_id}/memory")
    assert memory.status_code == 200, memory.text
    items = memory.json()["items"]
    assert len(items) == 1
    item = items[0]
    assert item["category"] == "fact"
    assert item["status"] == "active"
    assert item["source"] == "system"
    assert item["content"] == "项目名称：门店补货\n业务描述：门店要能一键向总部补货。"
    assert item["confirmed_at"]
    assert item["id"].startswith("pmem_")

    with Session(engine) as session:
        events = session.exec(
            select(AuditEvent).where(
                AuditEvent.object_type == "project_memory",
                AuditEvent.object_id == item["id"],
            )
        ).all()
        assert [event.action for event in events] == ["initialized"]
        assert (events[0].after or {})["project_id"] == project_id


def test_create_project_without_brief_writes_name_only(client):
    created = client.post(
        "/api/v1/projects",
        json={"code": "P-MEM-002", "name": "无描述项目"},
    )
    assert created.status_code == 200, created.text
    items = client.get(f"/api/v1/projects/{created.json()['id']}/memory").json()["items"]
    assert [item["content"] for item in items] == ["项目名称：无描述项目"]


def test_initialize_is_idempotent(client):
    created = client.post(
        "/api/v1/projects",
        json={"code": "P-MEM-003", "name": "幂等项目"},
    )
    project_id = created.json()["id"]

    with Session(engine) as session:
        tenant = _default_tenant(session)
        actor = _actor(session, tenant.id, settings.FIRST_SUPERUSER)
        project = session.get(Project, project_id)
        assert project is not None
        assert initialize_project_memory(session, actor, project) is None
        session.commit()
    items = client.get(f"/api/v1/projects/{project_id}/memory").json()["items"]
    assert len(items) == 1


def test_concurrent_initialize_writes_exactly_one_row(client):
    """两条连接并发初始化同一项目：唯一约束兜底，只能落一行、一条审计。"""
    created = client.post(
        "/api/v1/projects",
        json={"code": "P-MEM-RACE", "name": "并发项目"},
    )
    assert created.status_code == 200, created.text
    project_id = created.json()["id"]

    with Session(engine) as session:
        session.execute(delete(ProjectMemory).where(col(ProjectMemory.project_id) == project_id))
        session.commit()
        tenant = _default_tenant(session)
        actor = _actor(session, tenant.id, settings.FIRST_SUPERUSER)

    barrier = threading.Barrier(2)
    results: list[ProjectMemory | None] = []
    errors: list[Exception] = []

    def worker() -> None:
        try:
            with Session(engine) as session:
                project = session.get(Project, project_id)
                assert project is not None
                barrier.wait(timeout=10)
                results.append(initialize_project_memory(session, actor, project))
                session.commit()
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert errors == []
    inserted = [result for result in results if result is not None]
    assert len(inserted) == 1
    with Session(engine) as session:
        assert (
            len(
                session.exec(
                    select(ProjectMemory).where(col(ProjectMemory.project_id) == project_id)
                ).all()
            )
            == 1
        )
        audits = session.exec(
            select(AuditEvent).where(
                AuditEvent.object_type == "project_memory",
                AuditEvent.object_id == inserted[0].id,
            )
        ).all()
        assert len(audits) == 1


def test_create_project_rolls_back_when_memory_init_fails(client, monkeypatch):
    """项目与记忆同事务：记忆初始化失败时项目不能落库。"""

    def boom(*args, **kwargs):
        raise RuntimeError("memory init failed")

    monkeypatch.setattr("app.services.project.creation.initialize_project_memory", boom)
    with pytest.raises(RuntimeError):
        client.post("/api/v1/projects", json={"code": "P-MEM-TX", "name": "同事务项目"})

    with Session(engine) as session:
        assert session.exec(select(Project).where(Project.code == "P-MEM-TX")).first() is None


def test_same_project_retry_heals_missing_memory(client):
    """重复提交命中同 code/同 brief 的项目时，补写缺失的档案记忆。"""
    payload = {
        "code": "P-MEM-HEAL",
        "name": "自愈项目",
        "initial_brief": "重复提交也要有记忆。",
    }
    created = client.post("/api/v1/projects", json=payload)
    assert created.status_code == 200, created.text
    project_id = created.json()["id"]

    with Session(engine) as session:
        session.execute(delete(ProjectMemory).where(col(ProjectMemory.project_id) == project_id))
        session.commit()

    again = client.post("/api/v1/projects", json=payload)
    assert again.status_code == 200, again.text
    assert again.json()["id"] == project_id
    items = client.get(f"/api/v1/projects/{project_id}/memory").json()["items"]
    assert [item["content"] for item in items] == [
        "项目名称：自愈项目\n业务描述：重复提交也要有记忆。"
    ]


def test_memory_is_invisible_across_tenants(client):
    project_a = client.post(
        "/api/v1/projects",
        json={"code": "P-MEM-A", "name": "A 项目", "initial_brief": "A 的业务"},
    ).json()
    assert client.get(f"/api/v1/projects/{project_a['id']}/memory").status_code == 200

    with Session(engine) as session:
        tenant_b = Tenant(code="tenant-mem-b", name="B 租户")
        session.add(tenant_b)
        session.commit()
        session.refresh(tenant_b)
        user_b = AppUser(
            tenant_id=tenant_b.id,
            email="{{EMAIL_tenantb}}",
            display_name="B 用户",
            hashed_password=hash_password(PASSWORD),
            role="pm",
            department="dept-b",
        )
        session.add(user_b)
        session.commit()
        session.refresh(user_b)
        project_b = Project(
            tenant_id=tenant_b.id,
            code="P-MEM-B",
            name="B 项目",
            created_by=user_b.id,
            owner_id=user_b.id,
            department="dept-b",
            stage="lead",
        )
        session.add(project_b)
        session.commit()
        project_b_id = project_b.id
        actor_b = Actor(user_id=user_b.id, tenant_id=tenant_b.id, role="pm")
        assert initialize_project_memory(session, actor_b, project_b) is not None
        # 数据完整性防线：项目与记忆租户不一致的行也不能被本项目租户读到。
        session.add(
            ProjectMemory(
                tenant_id=tenant_b.id,
                project_id=project_a["id"],
                category="fact",
                content="串租户的伪造行",
                status="active",
                source="system",
            )
        )
        session.commit()

    with _as_user("{{EMAIL_tenantb}}", tenant_code="tenant-mem-b") as tenant_b_client:
        assert tenant_b_client.get(f"/api/v1/projects/{project_a['id']}/memory").status_code == 404
        own = tenant_b_client.get(f"/api/v1/projects/{project_b_id}/memory")
        assert own.status_code == 200
        assert [item["content"] for item in own.json()["items"]] == ["项目名称：B 项目"]

    # A 租户读自己的项目时，不能读到 B 租户写进来的同 project_id 行。
    own_items = client.get(f"/api/v1/projects/{project_a['id']}/memory").json()["items"]
    assert [item["content"] for item in own_items] == ["项目名称：A 项目\n业务描述：A 的业务"]
    # B 租户的项目对 A 租户不可见，读记忆同样 404。
    assert client.get(f"/api/v1/projects/{project_b_id}/memory").status_code == 404


def test_ingest_cli_path_also_writes_memory(client):
    """语料导入脚本建的项目与 API 建项目走同一个初始化。"""
    with Session(engine) as session:
        tenant = _default_tenant(session)
        user = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        actor = Actor(user_id=user.id, tenant_id=tenant.id, role="admin")
        project = ensure_project(session, Path("/tmp/corpus"), "P-MEM-CLI", False, actor)
        assert project is not None
        project_id = project.id

    items = client.get(f"/api/v1/projects/{project_id}/memory").json()["items"]
    assert [item["content"] for item in items] == ["项目名称：语料导入 · corpus"]
    assert items[0]["category"] == "fact"
    assert items[0]["status"] == "active"
    assert items[0]["source"] == "system"


def test_ingest_cli_heals_existing_project_memory():
    """CLI 命中已有项目时与 API 重复提交一样补写记忆；dry_run 不写。"""
    with Session(engine) as session:
        tenant = Tenant(code="tenant-cli-heal", name="CLI 自愈")
        session.add(tenant)
        session.commit()
        session.refresh(tenant)
        actor = Actor(user_id="usr_cli_heal", tenant_id=tenant.id, role="admin")
        project = ensure_project(session, Path("/tmp/corpus"), "P-MEM-CLI-HEAL", False, actor)
        assert project is not None
        project_id = project.id
        session.execute(delete(ProjectMemory).where(col(ProjectMemory.project_id) == project_id))
        session.commit()

        healed = ensure_project(session, Path("/tmp/other"), "P-MEM-CLI-HEAL", False, actor)
        assert healed is not None
        assert healed.id == project_id
        assert (
            len(
                session.exec(
                    select(ProjectMemory).where(col(ProjectMemory.project_id) == project_id)
                ).all()
            )
            == 1
        )

        session.execute(delete(ProjectMemory).where(col(ProjectMemory.project_id) == project_id))
        session.commit()
        dry = ensure_project(session, Path("/tmp/dry"), "P-MEM-CLI-HEAL", True, actor)
        assert dry is not None
        assert (
            session.exec(
                select(ProjectMemory).where(col(ProjectMemory.project_id) == project_id)
            ).all()
            == []
        )


def test_cli_module_initializes_project_in_fresh_process():
    """独立进程只导入 CLI 模块并跑 ensure_project，不能触发循环 ImportError。"""
    with Session(engine) as session:
        tenant = Tenant(code="tenant-cli-probe", name="CLI 探针")
        session.add(tenant)
        session.commit()
        session.refresh(tenant)
        tenant_id = tenant.id

    script = """
import os
from pathlib import Path

from sqlmodel import Session

from app.cli.ingest_corpus_helpers import ensure_project
from app.core.actor import Actor
from app.core.db import engine

with Session(engine) as session:
    actor = Actor(
        user_id="usr_cli_probe",
        tenant_id=os.environ["PMEM_PROBE_TENANT"],
        role="admin",
    )
    project = ensure_project(
        session, Path("/tmp/corpus-probe"), "P-MEM-CLI-PROBE", False, actor
    )
    assert project is not None
    print(project.id)
"""
    env = os.environ.copy()
    env["PMEM_PROBE_TENANT"] = tenant_id
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=API_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr

    with Session(engine) as session:
        project = session.exec(select(Project).where(Project.code == "P-MEM-CLI-PROBE")).one()
        memory = session.exec(
            select(ProjectMemory).where(ProjectMemory.project_id == project.id)
        ).one()
        assert memory.content == "项目名称：语料导入 · corpus-probe"


def _create_project(client, code: str) -> str:
    created = client.post("/api/v1/projects", json={"code": code, "name": f"{code} 项目"})
    assert created.status_code == 200, created.text
    return created.json()["id"]


def _memories(client, project_id: str, status: str = "all") -> list[dict]:
    resp = client.get(f"/api/v1/projects/{project_id}/memory?status={status}")
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


def test_memory_crud_endpoints_and_supersede_chain(client):
    """6 个记忆接口全链路：新增、编辑(取代)、确认、驳回、撤回与取代链准确性。"""
    project_id = _create_project(client, "P-MEM-CRUD")

    # 1) 人工新增两条：同 scope_key 的第二条必须取代第一条。
    first = client.post(
        f"/api/v1/projects/{project_id}/memory",
        json={
            "category": "decision",
            "title": "结算口径 v1",
            "content": "月结 30 天。",
            "scope_key": "topic:settlement",
        },
    )
    assert first.status_code == 200, first.text
    first_id = first.json()["id"]
    assert first.json()["status"] == "active"

    second = client.post(
        f"/api/v1/projects/{project_id}/memory",
        json={
            "category": "decision",
            "title": "结算口径 v2",
            "content": "月结 60 天。",
            "scope_key": "topic:settlement",
        },
    )
    assert second.status_code == 200, second.text
    second_id = second.json()["id"]
    assert second.json()["supersedes_id"] == first_id
    active = [
        row
        for row in _memories(client, project_id)
        if row["scope_key"] == "topic:settlement" and row["status"] == "active"
    ]
    assert [row["id"] for row in active] == [second_id]
    superseded = next(row for row in _memories(client, project_id) if row["id"] == first_id)
    assert superseded["status"] == "superseded"

    # 2) PATCH 生效条：新建版本并明确指向被编辑的旧条。
    patched = client.patch(
        f"/api/v1/projects/{project_id}/memory/{second_id}",
        json={"content": "月结 75 天（最终）。", "title": "结算口径 v3"},
    )
    assert patched.status_code == 200, patched.text
    third_id = patched.json()["id"]
    assert third_id != second_id
    assert patched.json()["status"] == "active"
    assert patched.json()["supersedes_id"] == second_id, "编辑必须建立取代链"
    superseded_again = next(row for row in _memories(client, project_id) if row["id"] == second_id)
    assert superseded_again["status"] == "superseded"

    # 3) PATCH 无 scope_key 的生效条：同样建立取代链，不允许 supersedes_id 为空。
    plain = client.post(
        f"/api/v1/projects/{project_id}/memory",
        json={"category": "preference", "title": "报表偏好", "content": "表格默认 20 行。"},
    )
    assert plain.status_code == 200, plain.text
    plain_id = plain.json()["id"]
    assert plain.json()["scope_key"] is None
    plain_patched = client.patch(
        f"/api/v1/projects/{project_id}/memory/{plain_id}",
        json={"content": "表格默认 50 行。"},
    )
    assert plain_patched.status_code == 200, plain_patched.text
    assert plain_patched.json()["supersedes_id"] == plain_id

    # 4) 撤回生效条。
    withdrawn = client.post(f"/api/v1/projects/{project_id}/memory/{third_id}/withdraw")
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["status"] == "withdrawn"
    assert all(row["id"] != third_id for row in _memories(client, project_id, "active"))

    # 5) 编辑已撤回条必须拒绝。
    rejected_edit = client.patch(
        f"/api/v1/projects/{project_id}/memory/{third_id}", json={"content": "改不动"}
    )
    assert rejected_edit.status_code == 409, rejected_edit.text


def test_pending_proposal_edit_stays_pending_and_needs_manual_confirm(client):
    """待确认 AI 提议被编辑后仍是 pending，绝不绕过人工确认直接生效（ADR-0003）。"""
    from app.models import ProjectMemory

    project_id = _create_project(client, "P-MEM-PENDING")
    with Session(engine) as session:
        project = session.get(Project, project_id)
        assert project is not None
        pending = ProjectMemory(
            tenant_id=project.tenant_id,
            project_id=project_id,
            category="decision",
            title="AI 提议",
            content="AI 认为每月对账一次。",
            status="pending",
            source="ai",
            source_ref={"run_id": "run_test"},
        )
        session.add(pending)
        session.commit()
        session.refresh(pending)
        pending_id = pending.id

    edited = client.patch(
        f"/api/v1/projects/{project_id}/memory/{pending_id}",
        json={"content": "人工修正：每两周对账一次。"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["status"] == "pending", "编辑提议不得生效"
    assert edited.json()["id"] == pending_id
    assert all(row["id"] != pending_id for row in _memories(client, project_id, "active"))

    # 确认后才生效，且取代链为空（此前没有生效版本）。
    confirmed = client.post(f"/api/v1/projects/{project_id}/memory/{pending_id}/confirm", json={})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "active"
    assert confirmed.json()["supersedes_id"] is None
    assert any(row["id"] == pending_id for row in _memories(client, project_id, "active"))


def test_reject_pending_proposal_keeps_it_out_of_active(client):
    """驳回 pending 提议：状态 rejected，不进生效目录，也不能再次确认。"""
    from app.models import ProjectMemory

    project_id = _create_project(client, "P-MEM-REJECT")
    with Session(engine) as session:
        project = session.get(Project, project_id)
        assert project is not None
        pending = ProjectMemory(
            tenant_id=project.tenant_id,
            project_id=project_id,
            category="exclusion",
            title="AI 提议不做",
            content="AI 认为本期不做导出。",
            status="pending",
            source="ai",
            source_ref={"run_id": "run_reject"},
        )
        session.add(pending)
        session.commit()
        session.refresh(pending)
        pending_id = pending.id

    rejected = client.post(f"/api/v1/projects/{project_id}/memory/{pending_id}/reject")
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert all(row["id"] != pending_id for row in _memories(client, project_id, "active"))

    confirm_again = client.post(
        f"/api/v1/projects/{project_id}/memory/{pending_id}/confirm", json={}
    )
    assert confirm_again.status_code == 409, confirm_again.text


def test_memory_endpoints_reject_locked_project(client):
    """锁版项目：新增/编辑/确认/驳回/撤回全部拒绝，只读接口正常。"""
    project_id = _create_project(client, "P-MEM-LOCK")
    created = client.post(
        f"/api/v1/projects/{project_id}/memory",
        json={"category": "decision", "title": "锁前口径", "content": "锁版前写入。"},
    )
    assert created.status_code == 200, created.text
    memory_id = created.json()["id"]

    requirement = client.post(
        f"/api/v1/projects/{project_id}/requirements",
        json={
            "origin": "greenfield",
            "code": "R-MEM-LOCK-1",
            "name": "锁版用需求",
            "description": "用于触发评审锁版的占位需求。",
            "priority": "P1",
            "role": "店长",
            "terminal": "admin",
            "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 1, "test": 0},
        },
    )
    assert requirement.status_code == 200, requirement.text
    with Session(engine) as session:
        tenant = _default_tenant(session)
        actor = Actor(user_id="dev-admin", tenant_id=tenant.id, role=ROLE_ADMIN)
        scope = closure_review_service.build_scope(session, actor, project_id)
        session.add(
            audit_service.record(
                session,
                actor,
                object_type=CLOSURE_REVIEW_OBJECT_TYPE,
                object_id=project_id,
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
    submitted = client.post(f"/api/v1/projects/{project_id}/reviews", json={})
    assert submitted.status_code == 200, submitted.text

    blocked = client.post(
        f"/api/v1/projects/{project_id}/memory",
        json={"category": "decision", "content": "锁版后写入。"},
    )
    assert blocked.status_code == 409, blocked.text
    assert (
        client.patch(
            f"/api/v1/projects/{project_id}/memory/{memory_id}", json={"content": "x"}
        ).status_code
        == 409
    )
    assert (
        client.post(f"/api/v1/projects/{project_id}/memory/{memory_id}/withdraw").status_code == 409
    )
    assert client.get(f"/api/v1/projects/{project_id}/memory").status_code == 200
