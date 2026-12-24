import time
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from app.core.actor import Actor
from app.core.config import settings
from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyRun,
    AppUser,
    AuditEvent,
    CapabilityTemplate,
    Customer,
    Project,
    ProjectMember,
    ProjectRequirement,
    Prototype,
    Tenant,
)
from app.schemas.atom import ProjectCreate
from app.services import project_service
from fastapi.testclient import TestClient
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

PASSWORD = "scope123"


def _default_tenant(session: Session) -> Tenant:
    tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
    assert tenant is not None
    return tenant


def _user(
    session: Session,
    tenant: Tenant,
    email: str,
    role: str,
    department: str | None = None,
) -> AppUser:
    user = AppUser(
        tenant_id=tenant.id,
        email=email,
        display_name=email.split("@")[0],
        hashed_password=hash_password(PASSWORD),
        role=role,
        department=department,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def _project(
    session: Session,
    tenant: Tenant,
    *,
    code: str,
    name: str,
    owner_id: str,
    department: str | None,
    stage: str = "lead",
    created_by: str | None = None,
) -> Project:
    project = Project(
        tenant_id=tenant.id,
        code=code,
        name=name,
        created_by=created_by,
        owner_id=owner_id,
        department=department,
        stage=stage,
    )
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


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


def _project_ids(response) -> set[str]:
    assert response.status_code == 200, response.text
    return {item["id"] for item in response.json()["items"]}


def _assert_forbidden_detail(test_client: TestClient, project_id: str) -> None:
    detail = test_client.get(f"/api/v1/projects/{project_id}")
    assert (
        detail.status_code == 404
        and "name" not in detail.json()
        and "requirements" not in detail.json()
    )
    requirements = test_client.get(f"/api/v1/projects/{project_id}/requirements")
    assert requirements.status_code == 404 and requirements.json().get("success") is False


def test_project_scope_matrix_and_requirement_visibility(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        admin = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        bd_owner = _user(session, tenant, "bd-owner@scope.local", "bd", "dept-a")
        bd_member = _user(session, tenant, "bd-member@scope.local", "bd", "dept-b")
        _user(session, tenant, "bd-other@scope.local", "bd", "dept-a")
        _user(session, tenant, "pm-a@scope.local", "pm", "dept-a")
        _user(session, tenant, "pm-b@scope.local", "pm", "dept-b")
        pm_cross = _user(session, tenant, "pm-cross@scope.local", "pm", "dept-b")
        _user(session, tenant, "reviewer-a@scope.local", "reviewer", "dept-a")
        reviewer_cross = _user(session, tenant, "reviewer-cross@scope.local", "reviewer", "dept-b")
        _user(session, tenant, "qa-a@scope.local", "qa", "dept-a")
        _user(session, tenant, "qa-b@scope.local", "qa", "dept-b")

        project_own = _project(
            session,
            tenant,
            code="P-SCOPE-OWN",
            name="本人创建",
            owner_id=bd_owner.id,
            department="dept-a",
        )
        project_member = _project(
            session,
            tenant,
            code="P-SCOPE-MEMBER",
            name="本人参与",
            owner_id=admin.id,
            department="dept-b",
        )
        project_dept_a = _project(
            session,
            tenant,
            code="P-SCOPE-DEPT-A",
            name="甲部门项目",
            owner_id=admin.id,
            department="dept-a",
        )
        project_dept_b = _project(
            session,
            tenant,
            code="P-SCOPE-DEPT-B",
            name="乙部门项目",
            owner_id=admin.id,
            department="dept-b",
        )
        project_archive = _project(
            session,
            tenant,
            code="P-SCOPE-ARCHIVE",
            name="已归档本人项目",
            owner_id=bd_owner.id,
            department="dept-a",
            stage="archive",
        )
        session.add(
            ProjectMember(
                tenant_id=tenant.id,
                project_id=project_member.id,
                user_id=bd_member.id,
            )
        )
        # PM/reviewer personal relations must NOT widen department scope.
        session.add(
            ProjectMember(
                tenant_id=tenant.id,
                project_id=project_dept_a.id,
                user_id=pm_cross.id,
            )
        )
        session.add(
            ProjectMember(
                tenant_id=tenant.id,
                project_id=project_dept_a.id,
                user_id=reviewer_cross.id,
            )
        )
        session.commit()
        project_own_id = project_own.id
        project_member_id = project_member.id
        project_dept_a_id = project_dept_a.id
        project_dept_b_id = project_dept_b.id
        project_archive_id = project_archive.id

    all_projects = {
        project_own_id,
        project_member_id,
        project_dept_a_id,
        project_dept_b_id,
    }
    expected = {
        "bd-owner@scope.local": {project_own_id, project_archive_id},
        "bd-member@scope.local": {project_member_id},
        "bd-other@scope.local": set(),
        "pm-a@scope.local": {project_own_id, project_dept_a_id, project_archive_id},
        "pm-b@scope.local": {project_member_id, project_dept_b_id},
        "reviewer-a@scope.local": {project_own_id, project_dept_a_id, project_archive_id},
        "pm-cross@scope.local": {project_member_id, project_dept_b_id},
        "reviewer-cross@scope.local": {project_member_id, project_dept_b_id},
        "qa-a@scope.local": {project_own_id, project_dept_a_id, project_archive_id},
        "qa-b@scope.local": {project_member_id, project_dept_b_id},
    }

    for email, visible in expected.items():
        with _as_user(email) as scoped:
            listed = scoped.get("/api/v1/projects", params={"include_archived": True})
            assert _project_ids(listed) == visible, (email, listed.text)
            assert listed.json()["total"] == len(visible)
            assert listed.json()["counts"]["total"] == len(visible)
            active = {pid for pid in visible if pid != project_archive_id}
            assert listed.json()["counts"]["active"] == len(active)
            default_list = scoped.get("/api/v1/projects")
            assert _project_ids(default_list) == active, (email, default_list.text)
            for project_id in visible:
                assert scoped.get(f"/api/v1/projects/{project_id}").status_code == 200
                assert scoped.get(f"/api/v1/projects/{project_id}/requirements").status_code == 200
            for project_id in all_projects - visible:
                _assert_forbidden_detail(scoped, project_id)
            if project_archive_id not in visible:
                _assert_forbidden_detail(scoped, project_archive_id)

    admin_list = client.get("/api/v1/projects", params={"include_archived": True})
    assert (
        _project_ids(admin_list) == all_projects | {project_archive_id}
        and admin_list.json()["counts"]["total"] == 5
        and client.get(f"/api/v1/projects/{project_dept_b_id}").status_code == 200
    )


def test_other_tenant_project_is_invisible_both_ways(client):
    with Session(engine) as session:
        tenant_a = _default_tenant(session)
        tenant_b = Tenant(code="tenant-b", name="B 租户")
        session.add(tenant_b)
        session.commit()
        session.refresh(tenant_b)
        user_a = _user(session, tenant_a, "tenant-a@scope.local", "bd", "dept-a")
        user_b = _user(session, tenant_b, "tenant-b@scope.local", "bd", "dept-b")
        project_a = _project(
            session,
            tenant_a,
            code="P-TENANT-A",
            name="A 项目",
            owner_id=user_a.id,
            department="dept-a",
        )
        project_b = _project(
            session,
            tenant_b,
            code="P-TENANT-B",
            name="B 项目",
            owner_id=user_b.id,
            department="dept-b",
        )
        project_a_id = project_a.id
        project_b_id = project_b.id

    admin_a_list = client.get("/api/v1/projects", params={"include_archived": True})
    assert (
        project_a_id in _project_ids(admin_a_list)
        and project_b_id not in _project_ids(admin_a_list)
        and client.get(f"/api/v1/projects/{project_b_id}").status_code == 404
        and client.get(f"/api/v1/projects/{project_b_id}/requirements").status_code == 404
    )

    with _as_user("tenant-b@scope.local", tenant_code="tenant-b") as tenant_b_client:
        listed = tenant_b_client.get("/api/v1/projects", params={"include_archived": True})
        assert project_b_id in _project_ids(listed)
        assert project_a_id not in _project_ids(listed)
        assert tenant_b_client.get(f"/api/v1/projects/{project_a_id}").status_code == 404

    with _as_user("tenant-a@scope.local") as tenant_a_client:
        assert tenant_a_client.get(f"/api/v1/projects/{project_b_id}").status_code == 404


def test_cross_tenant_associations_are_rejected_and_names_do_not_leak(client):
    with Session(engine) as session:
        tenant_a = _default_tenant(session)
        tenant_b = Tenant(code="tenant-b", name="B 租户")
        session.add(tenant_b)
        session.commit()
        session.refresh(tenant_b)
        user_a = _user(session, tenant_a, "link-a@scope.local", "pm", "dept-a")
        user_b = _user(session, tenant_b, "link-b@scope.local", "pm", "dept-b")
        customer_a = Customer(tenant_id=tenant_a.id, name="A 客户")
        customer_b = Customer(tenant_id=tenant_b.id, name="B 客户")
        session.add(customer_a)
        session.add(customer_b)
        session.commit()
        session.refresh(customer_a)
        session.refresh(customer_b)
        customer_a_id = customer_a.id
        customer_b_id = customer_b.id
        user_a_id = user_a.id
        user_b_id = user_b.id

    bad_customer = client.post(
        "/api/v1/projects",
        json={
            "code": "P-LINK-BAD-CUSTOMER",
            "name": "错配客户",
            "customer_id": customer_b_id,
        },
    )
    assert (
        bad_customer.status_code == 400
        and bad_customer.json()["error"]["code"] == "INVALID_CUSTOMER"
    )

    bad_owner = client.post(
        "/api/v1/projects",
        json={"code": "P-LINK-BAD-OWNER", "name": "错配负责人", "owner_id": user_b_id},
    )
    assert bad_owner.status_code == 400 and bad_owner.json()["error"]["code"] == "INVALID_OWNER"

    project = client.post(
        "/api/v1/projects",
        json={
            "code": "P-LINK-OK",
            "name": "同租户关联",
            "customer_id": customer_a_id,
            "owner_id": user_a_id,
            "department": "dept-a",
        },
    )
    assert project.status_code == 200, project.text
    project_id = project.json()["id"]

    assert (
        client.patch(
            f"/api/v1/projects/{project_id}", json={"customer_id": customer_b_id}
        ).status_code
        == 400
        and client.patch(f"/api/v1/projects/{project_id}", json={"owner_id": user_b_id}).status_code
        == 400
    )

    detail = client.get(f"/api/v1/projects/{project_id}").json()
    assert detail["customer_name"] == "A 客户" and detail["owner_name"] == "link-a"
    listed = client.get("/api/v1/projects", params={"q": "P-LINK-OK"}).json()["items"]
    listed_project = next(row for row in listed if row["id"] == project_id)
    assert listed_project["customer_name"] == "A 客户" and listed_project["owner_name"] == "link-a"

    with Session(engine) as session:
        row = session.get(Project, project_id)
        assert row is not None
        row.customer_id = customer_b_id
        row.owner_id = user_b_id
        session.add(row)
        session.commit()

    mismatched = client.get(f"/api/v1/projects/{project_id}")
    assert mismatched.status_code == 200
    payload = mismatched.json()
    assert (
        payload["customer_name"] is None
        and payload["owner_name"] is None
        and "B 客户" not in mismatched.text
        and "link-b" not in mismatched.text
    )

    listing = client.get("/api/v1/projects", params={"q": "P-LINK-OK"})
    assert listing.status_code == 200
    item = next(row for row in listing.json()["items"] if row["id"] == project_id)
    assert (
        item["customer_name"] is None
        and item["owner_name"] is None
        and "B 客户" not in listing.text
        and "link-b" not in listing.text
    )


def test_list_pagination_search_and_archive_counts(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        admin = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        for index in range(201):
            session.add(
                Project(
                    tenant_id=tenant.id,
                    code=f"P-PAGE-{index:03d}",
                    name=f"分页项目 {index:03d}",
                    owner_id=admin.id,
                    department="dept-a",
                )
            )
        session.commit()

    first_page = client.get("/api/v1/projects", params={"limit": 20, "offset": 0})
    assert (
        first_page.status_code == 200
        and first_page.json()["total"] == 201
        and first_page.json()["counts"]["active"] == 201
        and len(first_page.json()["items"]) == 20
    )

    last_page = client.get("/api/v1/projects", params={"limit": 20, "offset": 200})
    assert last_page.status_code == 200 and len(last_page.json()["items"]) == 1

    found = client.get("/api/v1/projects", params={"q": "P-PAGE-000"})
    assert (
        found.status_code == 200
        and found.json()["total"] == 1
        and found.json()["items"][0]["code"] == "P-PAGE-000"
    )
    opened = client.get(f"/api/v1/projects/{found.json()['items'][0]['id']}")
    assert opened.status_code == 200 and opened.json()["code"] == "P-PAGE-000"

    with Session(engine) as session:
        tenant = _default_tenant(session)
        admin = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        session.add(
            Project(
                tenant_id=tenant.id,
                code="P-PAGE-ARCHIVE",
                name="归档项目",
                owner_id=admin.id,
                department="dept-a",
                stage="archive",
            )
        )
        session.commit()

    active = client.get("/api/v1/projects", params={"limit": 20})
    assert (
        active.json()["total"] == 201
        and active.json()["counts"]["active"] == 201
        and active.json()["counts"]["archive"] == 1
        and active.json()["counts"]["total"] == 202
    )

    archived = client.get(
        "/api/v1/projects",
        params={"stage": "archive", "include_archived": True},
    )
    assert (
        archived.status_code == 200
        and archived.json()["total"] == 1
        and archived.json()["items"][0]["code"] == "P-PAGE-ARCHIVE"
    )


def test_rounding_is_consistent_between_list_detail_roles_and_rows(client):
    atom = client.post(
        "/api/v1/atoms",
        json={
            "code": "REQ-ROUND-ONE",
            "name": "舍入验证",
            "statement": "舍入验证需求。",
            "module_path": "测试/舍入",
            "scope": {"terminals": ["管理后台"], "roles": ["运营"]},
            "rules": ["规则一"],
            "estimate": {"product": 1, "design": 1, "frontend": 1, "backend": 1, "test": 1},
            "acceptance": [{"scenario": "主流程", "then": "成功", "category": "main"}],
        },
    )
    assert atom.status_code == 200, atom.text
    version_id = atom.json()["current_version"]["id"]
    assert client.post(f"/api/v1/atoms/versions/{version_id}/publish").status_code == 200

    project = client.post("/api/v1/projects", json={"code": "P-ROUND", "name": "舍入项目"}).json()
    requirement = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={"code": "R-ROUND", "atom_version_id": version_id},
    )
    assert requirement.status_code == 200, requirement.text

    with Session(engine) as session:
        row = session.exec(
            select(ProjectRequirement).where(ProjectRequirement.project_id == project["id"])
        ).one()
        row.estimate = {
            "product": 0.004,
            "design": 0.005,
            "frontend": 0.006,
            "backend": 0.0,
            "test": 0.0,
        }
        session.add(row)
        session.commit()

    detail = client.get(f"/api/v1/projects/{project['id']}")
    assert detail.status_code == 200
    body = detail.json()
    line = body["requirements"][0]
    expected_totals = {
        "product": 0.0,
        "design": 0.01,
        "frontend": 0.01,
        "backend": 0.0,
        "test": 0.0,
    }
    assert (
        line["estimate"] == expected_totals
        and line["estimate_total"] == 0.02
        and body["totals"] == expected_totals
        and body["total_hours"] == 0.02
    )

    listing = client.get("/api/v1/projects", params={"q": "P-ROUND"})
    item = next(row for row in listing.json()["items"] if row["id"] == project["id"])
    assert (
        item["total_hours"] == body["total_hours"]
        and item["total_hours"] == round(sum(body["totals"].values()), 2)
        and line["estimate_total"] == round(sum(line["estimate"].values()), 2)
    )


def test_project_update_moves_latest_update_forward(client):
    project = client.post(
        "/api/v1/projects",
        json={"code": "P-UPDATED", "name": "更新时间项目", "department": "dept-a"},
    )
    assert project.status_code == 200, project.text
    project_id = project.json()["id"]

    first = client.get("/api/v1/projects", params={"q": "P-UPDATED"}).json()["items"][0]
    assert first["updated_at"] is not None
    before = datetime.fromisoformat(first["updated_at"])

    time.sleep(0.01)
    updated = client.patch(f"/api/v1/projects/{project_id}", json={"stage": "quoted"})
    assert updated.status_code == 200 and updated.json()["stage"] == "quoted"

    second = client.get("/api/v1/projects", params={"q": "P-UPDATED"}).json()["items"][0]
    after = datetime.fromisoformat(second["updated_at"])
    assert second["stage"] == "quoted" and after > before


def test_system_actor_default_owner_is_not_rejected(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        project = project_service.create_project(
            session,
            Actor(user_id="system-seed", tenant_id=tenant.id, role="admin"),
            ProjectCreate(code="P-SYSTEM-OWNER", name="系统种子项目"),
        )
        assert project.owner_id == "system-seed"


def test_bd_cannot_create_for_other_owner_or_department(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        bd_user = _user(session, tenant, "bd-create@scope.local", "bd", "dept-a")
        other_user = _user(session, tenant, "bd-other-create@scope.local", "bd", "dept-b")
        bd_user_id = bd_user.id
        other_user_id = other_user.id

    with _as_user("bd-create@scope.local") as bd_client:
        foreign_owner = bd_client.post(
            "/api/v1/projects",
            json={
                "code": "P-BD-FOREIGN-OWNER",
                "name": "越权负责人",
                "owner_id": other_user_id,
            },
        )
        assert foreign_owner.status_code == 400
        assert foreign_owner.json()["error"]["code"] == "OWNER_FORBIDDEN"

        foreign_department = bd_client.post(
            "/api/v1/projects",
            json={
                "code": "P-BD-FOREIGN-DEPT",
                "name": "越权部门",
                "department": "dept-b",
            },
        )
        assert foreign_department.status_code == 400
        assert foreign_department.json()["error"]["code"] == "DEPARTMENT_FORBIDDEN"

        created = bd_client.post("/api/v1/projects", json={"code": "P-BD-OWN", "name": "本人项目"})
        assert created.status_code == 200, created.text
        assert created.json()["department"] == "dept-a"
        detail = bd_client.get(f"/api/v1/projects/{created.json()['id']}")
        assert detail.status_code == 200
        assert detail.json()["owner_id"] == bd_user_id
        assert detail.json()["department"] == "dept-a"


def _create_published_atom(client: TestClient, code: str) -> str:
    created = client.post(
        "/api/v1/atoms",
        json={
            "code": code,
            "name": "活动排序原子",
            "statement": "用于活动排序验证。",
            "module_path": "测试/活动",
            "scope": {"terminals": ["管理后台"], "roles": ["运营"]},
            "rules": ["规则一"],
            "estimate": {"product": 1, "design": 1, "frontend": 1, "backend": 1, "test": 1},
            "acceptance": [{"scenario": "主流程", "then": "成功", "category": "main"}],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["current_version"]["id"]
    assert client.post(f"/api/v1/atoms/versions/{version_id}/publish").status_code == 200
    return version_id


def test_creator_survives_owner_transfer_and_legacy_audit(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        creator = _user(session, tenant, "creator@scope.local", "bd", "dept-a")
        new_owner = _user(session, tenant, "new-owner@scope.local", "bd", "dept-b")
        _user(session, tenant, "outsider@scope.local", "bd", "dept-c")
        creator_id = creator.id
        new_owner_id = new_owner.id

    with _as_user("creator@scope.local") as creator_client:
        created = creator_client.post(
            "/api/v1/projects", json={"code": "P-CREATOR", "name": "创建人保留项目"}
        )
        assert created.status_code == 200, created.text
        project_id = created.json()["id"]

    transferred = client.patch(f"/api/v1/projects/{project_id}", json={"owner_id": new_owner_id})
    assert transferred.status_code == 200, transferred.text

    with _as_user("creator@scope.local") as creator_client:
        listed = creator_client.get("/api/v1/projects", params={"q": "P-CREATOR"})
        assert project_id in _project_ids(listed)
        assert creator_client.get(f"/api/v1/projects/{project_id}").status_code == 200

    with _as_user("new-owner@scope.local") as owner_client:
        assert owner_client.get(f"/api/v1/projects/{project_id}").status_code == 200

    with _as_user("outsider@scope.local") as outsider_client:
        assert outsider_client.get(f"/api/v1/projects/{project_id}").status_code == 404

    # Historical row before created_by was introduced: the original "created"
    # audit is the trustworthy fallback when created_by is still null.
    with Session(engine) as session:
        tenant = _default_tenant(session)
        legacy = _project(
            session,
            tenant,
            code="P-CREATOR-LEGACY",
            name="历史创建人项目",
            owner_id=new_owner_id,
            department="dept-b",
            created_by=None,
        )
        session.add(
            AuditEvent(
                tenant_id=tenant.id,
                actor_id=creator_id,
                role="bd",
                object_type="project",
                object_id=legacy.id,
                action="created",
                at=datetime(2026, 1, 1, tzinfo=UTC),
            )
        )
        session.commit()
        legacy_id = legacy.id

    with _as_user("creator@scope.local") as creator_client:
        listed = creator_client.get("/api/v1/projects", params={"q": "P-CREATOR-LEGACY"})
        assert legacy_id in _project_ids(listed)
        assert creator_client.get(f"/api/v1/projects/{legacy_id}").status_code == 200

    with _as_user("outsider@scope.local") as outsider_client:
        assert outsider_client.get(f"/api/v1/projects/{legacy_id}").status_code == 404


def test_derived_baseline_and_prototype_follow_project_scope(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        admin = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        _user(session, tenant, "derived-a@scope.local", "pm", "dept-a")
        _user(session, tenant, "derived-b@scope.local", "pm", "dept-b")
        project = _project(
            session,
            tenant,
            code="P-DERIVED",
            name="派生资源项目",
            owner_id=admin.id,
            department="dept-a",
            created_by=admin.id,
        )
        prototype = Prototype(
            tenant_id=tenant.id,
            project_id=project.id,
            name="范围验证原型",
            created_by=admin.id,
        )
        session.add(prototype)
        session.commit()
        project_id = project.id
        prototype_id = prototype.id
        tenant_id = tenant.id

    # 原型必须挂在项目上：库层直接拒绝空项目（迁移后 project_id NOT NULL）
    with Session(engine) as session:
        with pytest.raises(IntegrityError):
            # 模型 project_id 已必填 str，从 Core insert 直插 NULL 验证库层兜底
            session.execute(
                insert(Prototype).values(tenant_id=tenant_id, project_id=None, name="无项目原型")
            )
        session.rollback()

    baseline = client.post(
        f"/api/v1/projects/{project_id}/baselines",
        json={"kind": "Q", "version": "v1", "snapshot": {"project": project_id}},
    )
    assert baseline.status_code == 200, baseline.text
    baseline_id = baseline.json()["id"]

    with _as_user("derived-a@scope.local") as same_dept:
        assert same_dept.get(f"/api/v1/baselines/{baseline_id}").status_code == 200
        assert same_dept.get(f"/api/v1/baselines/{baseline_id}/items").status_code == 200
        assert same_dept.post(f"/api/v1/baselines/{baseline_id}/verify").status_code == 200
        listed = same_dept.get("/api/v1/prototypes", params={"project_id": project_id})
        assert listed.status_code == 200, listed.text
        assert prototype_id in {item["id"] for item in listed.json()["items"]}
        visible_all = same_dept.get("/api/v1/prototypes")
        assert visible_all.status_code == 200
        assert prototype_id in {item["id"] for item in visible_all.json()["items"]}

    with _as_user("derived-b@scope.local") as other_dept:
        for path in (
            f"/api/v1/baselines/{baseline_id}",
            f"/api/v1/baselines/{baseline_id}/items",
        ):
            response = other_dept.get(path)
            assert response.status_code == 404, response.text
        assert other_dept.post(f"/api/v1/baselines/{baseline_id}/verify").status_code == 404
        assert (
            other_dept.get("/api/v1/prototypes", params={"project_id": project_id}).status_code
            == 404
        )
        assert other_dept.get(f"/api/v1/prototypes/{prototype_id}").status_code == 404
        assert other_dept.get(f"/api/v1/projects/{project_id}/prototype-package").status_code == 404


def test_project_search_covers_customer_industry_region_and_owner(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        admin = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        owner = _user(session, tenant, "searchowner@scope.local", "pm", "dept-a")
        customer = Customer(tenant_id=tenant.id, name="星海客户有限公司")
        session.add(customer)
        session.commit()
        session.refresh(customer)
        project = _project(
            session,
            tenant,
            code="P-SEARCH-FIELDS",
            name="搜索字段验证",
            owner_id=owner.id,
            department="dept-a",
            created_by=admin.id,
        )
        project.customer_id = customer.id
        project.industry = "跨境零售"
        project.region = "宁波北仑"
        session.add(project)
        session.commit()
        project_id = project.id

    for keyword in ("星海客户", "跨境零售", "宁波北仑", "searchowner"):
        listed = client.get("/api/v1/projects", params={"q": keyword, "include_archived": True})
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] == 1, (keyword, listed.text)
        assert listed.json()["items"][0]["id"] == project_id


def test_requirement_activity_drives_list_order_and_timestamp(client):
    atom_version_id = _create_published_atom(client, "REQ-ACTIVITY")
    older = client.post("/api/v1/projects", json={"code": "P-ACT-OLD", "name": "较早项目"})
    assert older.status_code == 200, older.text
    time.sleep(0.01)
    newer = client.post("/api/v1/projects", json={"code": "P-ACT-NEW", "name": "较新项目"})
    assert newer.status_code == 200, newer.text
    older_id = older.json()["id"]

    requirement = client.post(
        f"/api/v1/projects/{older_id}/requirements",
        json={"code": "R-ACT", "atom_version_id": atom_version_id},
    )
    assert requirement.status_code == 200, requirement.text

    first = client.get("/api/v1/projects", params={"q": "P-ACT", "limit": 1, "offset": 0})
    assert (
        first.status_code == 200
        and first.json()["total"] == 2
        and first.json()["items"][0]["code"] == "P-ACT-OLD"
    )

    second = client.get("/api/v1/projects", params={"q": "P-ACT", "limit": 1, "offset": 1})
    assert second.json()["items"][0]["code"] == "P-ACT-NEW"

    detail = client.get(f"/api/v1/projects/{older_id}")
    assert (
        detail.status_code == 200
        and detail.json()["updated_at"] == first.json()["items"][0]["updated_at"]
    )


def test_department_scoped_role_requires_department_on_create(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        _user(session, tenant, "pm-no-dept@scope.local", "pm", None)

    with _as_user("pm-no-dept@scope.local") as no_dept:
        response = no_dept.post(
            "/api/v1/projects", json={"code": "P-NO-DEPT", "name": "无部门项目"}
        )
        assert response.status_code == 400, response.text
        assert response.json()["error"]["code"] == "DEPARTMENT_REQUIRED"


def test_project_department_audit_filters(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        admin = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        assigned = _project(
            session,
            tenant,
            code="P-DEPT-ASSIGNED",
            name="有部门项目",
            owner_id=admin.id,
            department="dept-a",
            created_by=admin.id,
        )
        unassigned = _project(
            session,
            tenant,
            code="P-DEPT-UNASSIGNED",
            name="未归属项目",
            owner_id=admin.id,
            department=None,
            created_by=admin.id,
        )
        assigned_id = assigned.id
        unassigned_id = unassigned.id

    unassigned_page = client.get(
        "/api/v1/projects", params={"unassigned": True, "include_archived": True}
    )
    assert (
        unassigned_page.status_code == 200
        and unassigned_id in _project_ids(unassigned_page)
        and assigned_id not in _project_ids(unassigned_page)
        and unassigned_page.json()["total"] == len(_project_ids(unassigned_page))
    )

    dept_page = client.get(
        "/api/v1/projects", params={"department": "dept-a", "include_archived": True}
    )
    assert (
        dept_page.status_code == 200
        and assigned_id in _project_ids(dept_page)
        and unassigned_id not in _project_ids(dept_page)
    )


def test_admin_user_department_audit_filters(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        _user(session, tenant, "dept-a-user@scope.local", "pm", "dept-a")
        _user(session, tenant, "no-dept-user@scope.local", "pm", None)

    unassigned = client.get("/api/v1/auth/users", params={"unassigned": True})
    assert unassigned.status_code == 200, unassigned.text
    unassigned_emails = {row["email"] for row in unassigned.json()}
    assert (
        "no-dept-user@scope.local" in unassigned_emails
        and "dept-a-user@scope.local" not in unassigned_emails
    )

    dept_a = client.get("/api/v1/auth/users", params={"department": "dept-a"})
    assert dept_a.status_code == 200, dept_a.text
    dept_emails = {row["email"] for row in dept_a.json()}
    assert (
        "dept-a-user@scope.local" in dept_emails and "no-dept-user@scope.local" not in dept_emails
    )


def test_prototype_list_and_preview_follow_current_project_scope(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        admin = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        pm = _user(session, tenant, "proto-scope@scope.local", "pm", "dept-a")
        project = _project(
            session,
            tenant,
            code="P-PROTO-SCOPE",
            name="原型授权项目",
            owner_id=admin.id,
            department="dept-a",
            created_by=admin.id,
        )
        linked = Prototype(
            tenant_id=tenant.id,
            project_id=project.id,
            name="项目原型",
            created_by=pm.id,
        )
        sibling = Prototype(
            tenant_id=tenant.id,
            project_id=project.id,
            name="同项目第二个原型",
            created_by=pm.id,
        )
        session.add(linked)
        session.add(sibling)
        session.commit()
        linked_id = linked.id
        sibling_id = sibling.id
        pm_id = pm.id

    with _as_user("proto-scope@scope.local") as pm_client:
        listed = pm_client.get("/api/v1/prototypes")
        assert listed.status_code == 200, listed.text
        assert {row["id"] for row in listed.json()["items"]} == {linked_id, sibling_id}

        preview = pm_client.post(f"/api/v1/prototypes/{linked_id}/preview-session")
        assert preview.status_code == 200, preview.text
        client.post("/api/v1/rbac/departments", json={"name": "dept-b"})
        changed = client.patch(f"/api/v1/auth/users/{pm_id}", json={"department": "dept-b"})
        assert changed.status_code == 200, changed.text

        after = pm_client.get("/api/v1/prototypes")
        assert after.status_code == 200
        assert after.json()["items"] == [] and after.json()["total"] == 0
        assert pm_client.get(f"/api/v1/prototypes/{linked_id}").status_code == 404
        # Existing preview cookie must be re-evaluated, not keep parent-project data.
        assert pm_client.get(f"/prototype-viewer/{linked_id}").status_code == 403
        assert (
            pm_client.get(f"/prototype-files/{linked_id}/pages/admin/a01.html").status_code == 403
        )

        # 失去项目可见性后，连预览会话也不能再签发
        assert pm_client.post(f"/api/v1/prototypes/{sibling_id}/preview-session").status_code == 404


def test_missing_creator_audit_does_not_promote_current_owner(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        old_owner = _user(session, tenant, "old-owner@scope.local", "bd", "dept-a")
        new_owner = _user(session, tenant, "new-owner-unknown@scope.local", "bd", "dept-b")
        project = _project(
            session,
            tenant,
            code="P-CREATOR-UNKNOWN",
            name="创建人未知项目",
            owner_id=old_owner.id,
            department="dept-b",
            created_by=None,
        )
        project_id = project.id
        new_owner_id = new_owner.id

    transferred = client.patch(f"/api/v1/projects/{project_id}", json={"owner_id": new_owner_id})
    assert transferred.status_code == 200, transferred.text

    with _as_user("old-owner@scope.local") as old_client:
        assert old_client.get(f"/api/v1/projects/{project_id}").status_code == 404

    with _as_user("new-owner-unknown@scope.local") as owner_client:
        assert owner_client.get(f"/api/v1/projects/{project_id}").status_code == 200


def test_agent_assembly_runs_follow_project_scope(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        admin = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        project = _project(
            session,
            tenant,
            code="P-ASSEMBLY-SCOPE",
            name="装配权限项目",
            owner_id=admin.id,
            department="dept-a",
            created_by=admin.id,
        )
        _user(session, tenant, "assembly-b@scope.local", "pm", "dept-b")
        run = AgentAssemblyRun(
            tenant_id=tenant.id,
            project_id=project.id,
            actor_id=admin.id,
            input_text="客户要订单查询",
            intent={"action": "query", "object": "order"},
            status="pending_review",
        )
        session.add(run)
        session.commit()
        project_id = project.id
        run_id = run.id

    with _as_user("assembly-b@scope.local") as other_dept:
        for path in (
            f"/api/v1/agent/runs?project_id={project_id}",
            f"/api/v1/agent/runs/{run_id}",
            f"/api/v1/agent/runs/{run_id}/candidates",
        ):
            assert other_dept.get(path).status_code == 404, path
        created = other_dept.post(
            "/api/v1/agent/runs",
            json={"project_id": project_id, "text": "客户要订单查询"},
        )
        assert created.status_code == 404, created.text

    assert (
        client.get(f"/api/v1/agent/runs/{run_id}").status_code == 200
        and client.get("/api/v1/agent/runs", params={"project_id": project_id}).status_code == 200
    )


def test_agent_assembly_summaries_follow_current_project_scope(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        creator = _user(session, tenant, "assembly-creator@scope.local", "pm", "dept-a")
        new_owner = _user(session, tenant, "assembly-new-owner@scope.local", "pm", "dept-b")
        project = _project(
            session,
            tenant,
            code="P-ASSEMBLY-TRANSFER",
            name="装配转交项目",
            owner_id=creator.id,
            department="dept-a",
        )
        run = AgentAssemblyRun(
            tenant_id=tenant.id,
            project_id=project.id,
            actor_id=creator.id,
            input_text="客户要新增商品",
            intent={"action": "create", "object": "商品"},
            status="pending_review",
        )
        session.add(run)
        session.commit()
        session.refresh(run)
        template = session.exec(
            select(CapabilityTemplate).where(CapabilityTemplate.tenant_id == tenant.id)
        ).first()
        if template is None:
            # The endpoint below creates the default templates through the
            # regular admin path, keeping this test on the app boundary.
            response = client.post("/api/v1/capabilities/templates/seed-defaults")
            assert response.status_code == 200, response.text
            template = session.exec(
                select(CapabilityTemplate).where(CapabilityTemplate.tenant_id == tenant.id)
            ).first()
        assert template is not None
        candidate = AgentAssemblyCandidate(
            tenant_id=tenant.id,
            run_id=run.id,
            template_id=template.id,
            object_type="商品",
            status="pending_review",
        )
        session.add(candidate)
        session.commit()
        project_id = project.id
        run_id = run.id
        candidate_id = candidate.id
        new_owner_id = new_owner.id

    with _as_user("assembly-creator@scope.local") as creator_client:
        assert creator_client.get(f"/api/v1/agent/runs/{run_id}").status_code == 200
        assert creator_client.get("/api/v1/agent/review-queue").status_code == 200
        assert any(
            row["id"] == candidate_id
            for row in creator_client.get("/api/v1/agent/review-queue").json()
        )

    with Session(engine) as session:
        project = session.get(Project, project_id)
        assert project is not None
        project.owner_id = new_owner_id
        project.department = "dept-b"
        session.add(project)
        session.commit()

    with _as_user("assembly-creator@scope.local") as creator_client:
        global_runs = creator_client.get("/api/v1/agent/runs")
        assert global_runs.status_code == 200, global_runs.text
        assert run_id not in {row["id"] for row in global_runs.json()}
        assert creator_client.get(f"/api/v1/agent/runs/{run_id}").status_code == 404
        queue = creator_client.get("/api/v1/agent/review-queue")
        assert queue.status_code == 200, queue.text
        assert candidate_id not in {row["id"] for row in queue.json()}
        reviewed = creator_client.post(
            f"/api/v1/agent/candidates/{candidate_id}/review",
            json={"decision": "reject"},
        )
        assert reviewed.status_code == 404, reviewed.text

    admin_runs = client.get("/api/v1/agent/runs")
    assert admin_runs.status_code == 200 and run_id in {row["id"] for row in admin_runs.json()}
    admin_queue = client.get("/api/v1/agent/review-queue")
    assert admin_queue.status_code == 200 and candidate_id in {
        row["id"] for row in admin_queue.json()
    }


def test_projectless_agent_runs_are_owner_only(client):
    with Session(engine) as session:
        tenant = _default_tenant(session)
        owner = _user(session, tenant, "projectless-owner@scope.local", "pm", "dept-a")
        other = _user(session, tenant, "projectless-other@scope.local", "pm", "dept-b")
        run = AgentAssemblyRun(
            tenant_id=tenant.id,
            project_id=None,
            actor_id=owner.id,
            input_text="无项目装配记录",
            intent={"action": "create", "object": "商品"},
            status="review_required",
        )
        session.add(run)
        session.commit()
        run_id = run.id
        other_email = other.email

    with _as_user("projectless-owner@scope.local") as owner_client:
        assert run_id in {row["id"] for row in owner_client.get("/api/v1/agent/runs").json()}
        assert owner_client.get(f"/api/v1/agent/runs/{run_id}").status_code == 200

    with _as_user(other_email) as other_client:
        assert run_id not in {row["id"] for row in other_client.get("/api/v1/agent/runs").json()}
        assert other_client.get(f"/api/v1/agent/runs/{run_id}").status_code == 404

    assert run_id in {row["id"] for row in client.get("/api/v1/agent/runs").json()}
