"""Contract tests for G7 (Multi-role RBAC + Last-Admin Guard) and G9 (Project 6-Stage Lifecycle)."""

from contextlib import contextmanager

from app.core.actor import ROLE_ADMIN, Actor
from app.core.config import settings
from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import AppUser, Project, Tenant
from app.models.rbac import ALL_PERMISSIONS, RBAC_PERMISSION_DOMAINS
from app.services import audit_service, closure_review_service
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from fastapi.testclient import TestClient
from sqlmodel import Session, select

PASSWORD = "rbac12345"


def _default_tenant(session: Session) -> Tenant:
    tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
    return tenant


def _pass_closure(project_id: str) -> None:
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


def _create_user(
    session: Session,
    tenant: Tenant,
    email: str,
    role: str,
    department: str | None = "华东一组",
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


@contextmanager
def _as_user(email: str):
    with TestClient(app) as user_client:
        login = user_client.post(
            "/api/v1/auth/login",
            json={"tenant_code": "default", "email": email, "password": PASSWORD},
        )
        assert login.status_code == 200, login.text
        user_client.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})
        yield user_client


def _create_published_atom(client: TestClient, code: str = "REQ-STAGE-001") -> str:
    created = client.post(
        "/api/v1/atoms",
        json={
            "code": code,
            "name": "阶段流转标准功能",
            "statement": "用于验证项目 6 态流转与多角色评审权限。",
            "module_path": "售前/阶段",
            "scope": {"terminals": ["管理后台"], "roles": ["管理员"]},
            "rules": ["规则一"],
            "estimate": {"product": 2, "design": 1, "frontend": 2, "backend": 3, "test": 2},
            "acceptance": [{"scenario": "主流程", "then": "通过", "category": "main"}],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["current_version"]["id"]
    pub = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert pub.status_code == 200, pub.text
    return version_id


def test_rbac_permission_catalog_and_system_role_seeding(client):
    """Contract: 6 domains × 23 permissions catalog and 4 built-in system roles are auto-seeded."""
    catalog = client.get("/api/v1/rbac/permissions")
    assert catalog.status_code == 200, catalog.text
    body = catalog.json()
    assert body["total_domains"] == 6
    assert body["total_permissions"] == 23
    assert len(body["domains"]) == len(RBAC_PERMISSION_DOMAINS) == 6
    assert set(body["all_permissions"]) == set(ALL_PERMISSIONS)

    roles_resp = client.get("/api/v1/rbac/roles")
    assert roles_resp.status_code == 200, roles_resp.text
    roles = {r["code"]: r for r in roles_resp.json()}
    assert {"bd", "pm", "reviewer", "admin"}.issubset(roles.keys())

    assert roles["bd"]["is_system"] is True
    assert roles["bd"]["data_scope"] == "own"
    assert "agent.chat" in roles["bd"]["permissions"]
    assert "review.approve" not in roles["bd"]["permissions"]

    assert roles["pm"]["is_system"] is True
    assert roles["pm"]["data_scope"] == "department"
    assert "asset.publish" in roles["pm"]["permissions"]
    assert "promotion.approve" in roles["pm"]["permissions"]

    assert roles["reviewer"]["is_system"] is True
    assert roles["reviewer"]["data_scope"] == "department"
    assert "review.approve" in roles["reviewer"]["permissions"]
    # 工时只能由组长/评审负责人与管理员手工维护，商务与产品经理都没有该权限。
    assert "estimate.edit" in roles["reviewer"]["permissions"]
    assert "estimate.edit" not in roles["bd"]["permissions"]
    assert "estimate.edit" not in roles["pm"]["permissions"]

    assert roles["admin"]["is_system"] is True
    assert roles["admin"]["data_scope"] == "all"
    assert set(roles["admin"]["permissions"]) == set(ALL_PERMISSIONS)


def test_custom_role_crud_and_system_role_protection(client):
    """Contract: custom roles support CRUD; system roles cannot be deleted."""
    bad_perm = client.post(
        "/api/v1/rbac/roles",
        json={
            "code": "bad_role",
            "name": "非法权限角色",
            "data_scope": "own",
            "permissions": ["nonexistent.perm"],
        },
    )
    assert bad_perm.status_code == 400
    assert bad_perm.json()["error"]["code"] == "INVALID_PERMISSIONS"

    created = client.post(
        "/api/v1/rbac/roles",
        json={
            "code": "key_account_director",
            "name": "大客户售前总监",
            "description": "跨部门查看项目与审阅方案",
            "data_scope": "department",
            "permissions": ["project.view", "scope.export", "review.approve"],
        },
    )
    assert created.status_code == 200, created.text
    role = created.json()
    assert role["is_system"] is False
    assert role["data_scope"] == "department"
    assert set(role["permissions"]) == {"project.view", "scope.export", "review.approve"}

    dup = client.post(
        "/api/v1/rbac/roles",
        json={"code": "key_account_director", "name": "重复角色", "data_scope": "own"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "ROLE_CODE_EXISTS"

    updated = client.patch(
        f"/api/v1/rbac/roles/{role['id']}",
        json={
            "name": "大客户售前总监（升级）",
            "data_scope": "all",
            "permissions": ["project.view", "scope.export", "review.approve", "audit.view"],
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data_scope"] == "all"
    assert "audit.view" in updated.json()["permissions"]

    # System roles cannot be deleted
    roles = {r["code"]: r for r in client.get("/api/v1/rbac/roles").json()}
    del_sys = client.delete(f"/api/v1/rbac/roles/{roles['bd']['id']}")
    assert del_sys.status_code == 409
    assert del_sys.json()["error"]["code"] == "SYSTEM_ROLE_PROTECTED"

    # Built-in admin role cannot be stripped of rbac.manage
    strip_admin = client.patch(
        f"/api/v1/rbac/roles/{roles['admin']['id']}",
        json={"permissions": ["project.view"]},
    )
    assert strip_admin.status_code == 409
    assert strip_admin.json()["error"]["code"] == "LAST_ADMIN_PROTECTED"

    # Custom role can be deleted
    deleted = client.delete(f"/api/v1/rbac/roles/{role['id']}")
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["deleted"] is True


def test_multi_role_union_permissions_and_max_data_scope(client):
    """Contract: bd (own) + reviewer (department) yields union permissions & department scope."""
    atom_version_id = _create_published_atom(client, code="REQ-UNION-001")
    with Session(engine) as session:
        tenant = _default_tenant(session)
        admin = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        combo_user = _create_user(session, tenant, "combo@rbac.local", "bd", "华东一组")
        peer_project = Project(
            tenant_id=tenant.id,
            code="P-DEPT-PEER",
            name="同部门他人项目",
            owner_id=admin.id,
            department="华东一组",
            stage="lead",
        )
        other_dept_project = Project(
            tenant_id=tenant.id,
            code="P-DEPT-OTHER",
            name="跨部门项目",
            owner_id=admin.id,
            department="华南二组",
            stage="lead",
        )
        session.add(peer_project)
        session.add(other_dept_project)
        session.commit()
        session.refresh(peer_project)
        session.refresh(other_dept_project)
        combo_user_id = combo_user.id
        peer_project_id = peer_project.id
        other_dept_project_id = other_dept_project.id

    # Before multi-role assignment: pure bd (own) cannot see peer_project
    with _as_user("combo@rbac.local") as combo_client:
        assert combo_client.get(f"/api/v1/projects/{peer_project_id}").status_code == 404

    # Assign bd (own) + reviewer (department)
    assigned = client.put(
        f"/api/v1/rbac/users/{combo_user_id}/roles",
        json={"role_codes": ["bd", "reviewer"]},
    )
    assert assigned.status_code == 200, assigned.text
    body = assigned.json()
    assert set(body["role_codes"]) == {"bd", "reviewer"}
    assert body["effective_data_scope"] == "department"
    assert "agent.chat" in body["effective_permissions"]
    assert "review.submit" in body["effective_permissions"]
    assert "review.approve" in body["effective_permissions"]
    assert "audit.view" in body["effective_permissions"]
    assert body["primary_role"] == "reviewer"

    # After assignment: max scope is department -> sees peer_project, blocked from other_dept
    # Union permissions -> can add requirement, submit review (bd), AND approve review (reviewer)!
    with _as_user("combo@rbac.local") as combo_client:
        assert combo_client.get(f"/api/v1/projects/{peer_project_id}").status_code == 200
        assert combo_client.get(f"/api/v1/projects/{other_dept_project_id}").status_code == 404

        req = combo_client.post(
            f"/api/v1/projects/{peer_project_id}/requirements",
            json={"code": "R-UNION-1", "atom_version_id": atom_version_id},
        )
        assert req.status_code == 200, req.text

        _pass_closure(peer_project_id)
        submitted = combo_client.post(f"/api/v1/projects/{peer_project_id}/reviews", json={})
        assert submitted.status_code == 200, submitted.text
        review_id = submitted.json()["id"]

        approved = combo_client.post(
            f"/api/v1/projects/{peer_project_id}/reviews/{review_id}/approve",
            json={"comment": "兼任组长核定通过"},
        )
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "approved"


def test_last_admin_protection_blocks_lockout(client):
    """Contract: removing or deactivating the last active admin returns 409 LAST_ADMIN_PROTECTED."""
    with Session(engine) as session:
        tenant = _default_tenant(session)
        admins = list(
            session.exec(
                select(AppUser).where(
                    AppUser.tenant_id == tenant.id,
                    AppUser.role == "admin",
                    AppUser.is_active == True,  # noqa: E712
                )
            ).all()
        )
        assert len(admins) == 1
        sole_admin_id = admins[0].id
        second_user = _create_user(session, tenant, "backup-admin@rbac.local", "pm", "产品部")
        second_user_id = second_user.id

    # Attempt 1: demote sole admin via RBAC PUT -> 409 LAST_ADMIN_PROTECTED
    demote_rbac = client.put(
        f"/api/v1/rbac/users/{sole_admin_id}/roles",
        json={"role_codes": ["pm"]},
    )
    assert demote_rbac.status_code == 409, demote_rbac.text
    assert demote_rbac.json()["error"]["code"] == "LAST_ADMIN_PROTECTED"

    # Attempt 2: deactivate sole admin via auth PATCH -> 409 LAST_ADMIN_PROTECTED
    deactivate = client.patch(
        f"/api/v1/auth/users/{sole_admin_id}",
        json={"is_active": False},
    )
    assert deactivate.status_code == 409, deactivate.text
    assert deactivate.json()["error"]["code"] == "LAST_ADMIN_PROTECTED"

    # Promote second user to admin, then demoting sole_admin succeeds
    promote = client.put(
        f"/api/v1/rbac/users/{second_user_id}/roles",
        json={"role_codes": ["admin", "pm"]},
    )
    assert promote.status_code == 200, promote.text

    demote_ok = client.put(
        f"/api/v1/rbac/users/{sole_admin_id}/roles",
        json={"role_codes": ["pm"]},
    )
    assert demote_ok.status_code == 200, demote_ok.text
    assert demote_ok.json()["role_codes"] == ["pm"]


def test_project_six_stage_enum_and_review_lifecycle_sync(client):
    """Contract: formal 6 stages (lead/scoping/prototyping/review/approved/archived) sync."""
    atom_version_id = _create_published_atom(client, code="REQ-STAGE-LIFE")

    # Invalid stage rejected
    bad = client.post(
        "/api/v1/projects",
        json={"code": "P-STAGE-BAD", "name": "非法阶段项目", "stage": "unknown_stage"},
    )
    assert bad.status_code == 400, bad.text
    assert bad.json()["error"]["code"] == "INVALID_PROJECT_STAGE"

    # Create project -> default lead
    created = client.post(
        "/api/v1/projects",
        json={"code": "P-STAGE-FLOW", "name": "六态流转项目", "department": "产品部"},
    )
    assert created.status_code == 200, created.text
    project_id = created.json()["id"]
    assert created.json()["stage"] == "lead"

    # Manual transitions: lead -> scoping -> prototyping
    for next_stage in ("scoping", "prototyping"):
        upd = client.patch(f"/api/v1/projects/{project_id}", json={"stage": next_stage})
        assert upd.status_code == 200, upd.text
        assert upd.json()["stage"] == next_stage

    req = client.post(
        f"/api/v1/projects/{project_id}/requirements",
        json={"code": "R-STAGE-1", "atom_version_id": atom_version_id},
    )
    assert req.status_code == 200, req.text

    _pass_closure(project_id)
    # Submit review -> stage becomes "review"
    rev1 = client.post(f"/api/v1/projects/{project_id}/reviews", json={"comment": "初次送审"})
    assert rev1.status_code == 200, rev1.text
    assert client.get(f"/api/v1/projects/{project_id}").json()["stage"] == "review"

    # Reject review -> stage rolls back to "scoping"
    rej = client.post(
        f"/api/v1/projects/{project_id}/reviews/{rev1.json()['id']}/reject",
        json={"comment": "请细化方案"},
    )
    assert rej.status_code == 200, rej.text
    assert client.get(f"/api/v1/projects/{project_id}").json()["stage"] == "scoping"

    # Resubmit -> "review", Approve -> "approved"
    rev2 = client.post(f"/api/v1/projects/{project_id}/reviews", json={"comment": "二次送审"})
    assert rev2.status_code == 200, rev2.text
    assert client.get(f"/api/v1/projects/{project_id}").json()["stage"] == "review"

    app_resp = client.post(
        f"/api/v1/projects/{project_id}/reviews/{rev2.json()['id']}/approve",
        json={"comment": "核定通过"},
    )
    assert app_resp.status_code == 200, app_resp.text
    assert client.get(f"/api/v1/projects/{project_id}").json()["stage"] == "approved"

    # Open revision -> stage becomes "scoping"
    opened = client.post(f"/api/v1/projects/{project_id}/reviews/{rev2.json()['id']}/revision")
    assert opened.status_code == 200, opened.text
    assert opened.json()["stage"] == "scoping"
    assert client.get(f"/api/v1/projects/{project_id}").json()["stage"] == "scoping"

    # Archive with formal "archived" stage -> excluded by default, shown with include_archived=True
    archived = client.patch(f"/api/v1/projects/{project_id}", json={"stage": "archived"})
    assert archived.status_code == 200, archived.text
    assert archived.json()["stage"] == "archived"

    default_ids = {item["id"] for item in client.get("/api/v1/projects").json()["items"]}
    assert project_id not in default_ids

    all_ids = {
        item["id"]
        for item in client.get("/api/v1/projects", params={"include_archived": True}).json()[
            "items"
        ]
    }
    assert project_id in all_ids


def test_asset_library_isolation_and_startup_solutions(client):
    """Contract: bd/reviewer cannot read asset library; bd keeps startup-solutions."""
    with Session(engine) as session:
        tenant = _default_tenant(session)
        _create_user(session, tenant, "bd_iso@test.local", "bd", department="华南商务部")
        _create_user(session, tenant, "rev_iso@test.local", "reviewer", department="华南商务部")
        _create_user(session, tenant, "pm_iso@test.local", "pm", department="华南商务部")

    asset_endpoints = [
        "/api/v1/atoms",
        "/api/v1/industry-solutions",
        "/api/v1/module-variants",
        "/api/v1/modules",
        "/api/v1/rules",
        "/api/v1/processes",
        "/api/v1/candidates",
    ]

    with _as_user("bd_iso@test.local") as bd_client:
        me_bd = bd_client.get("/api/v1/auth/me").json()
        assert "asset.view" not in me_bd["permissions"]
        for endpoint in asset_endpoints:
            assert bd_client.get(endpoint).status_code == 403, endpoint
        assert bd_client.get("/api/v1/projects/startup-solutions").status_code == 200

    with _as_user("rev_iso@test.local") as rev_client:
        me_rev = rev_client.get("/api/v1/auth/me").json()
        assert "asset.view" not in me_rev["permissions"]
        assert me_rev["data_scope"] == "department"
        for endpoint in asset_endpoints:
            assert rev_client.get(endpoint).status_code == 403, endpoint
        assert rev_client.get("/api/v1/projects/startup-solutions").status_code == 403

    with _as_user("pm_iso@test.local") as pm_client:
        assert pm_client.get("/api/v1/atoms").status_code == 200
        assert pm_client.get("/api/v1/industry-solutions").status_code == 200
        assert pm_client.get("/api/v1/candidates").status_code == 200


def test_department_review_submitter_and_role_reset(client):
    """Contract: reviewer sees same-dept submitter/content and system role supports reset."""
    atom_version_id = _create_published_atom(client, code="REQ-ISO-001")

    with Session(engine) as session:
        tenant = _default_tenant(session)
        _create_user(session, tenant, "bd_rev@test.local", "bd", department="华南商务部")
        _create_user(session, tenant, "rev_same@test.local", "reviewer", department="华南商务部")
        _create_user(session, tenant, "rev_other@test.local", "reviewer", department="华北商务部")

    with _as_user("bd_rev@test.local") as bd_client:
        prj = bd_client.post(
            "/api/v1/projects",
            json={"code": "P-ISO-001", "name": "华南客户商城项目"},
        )
        assert prj.status_code == 200, prj.text
        project_id = prj.json()["id"]
        req = bd_client.post(
            f"/api/v1/projects/{project_id}/requirements",
            json={"code": "R-ISO-1", "atom_version_id": atom_version_id},
        )
        assert req.status_code == 200, req.text
        _pass_closure(project_id)
        sub = bd_client.post(
            f"/api/v1/projects/{project_id}/reviews",
            json={"comment": "客户确认首期 1 项核心功能，请主管复核工时"},
        )
        assert sub.status_code == 200, sub.text
        review_id = sub.json()["id"]
        assert sub.json()["submitted_by_name"] == "bd_rev"
        assert sub.json()["submit_comment"] == "客户确认首期 1 项核心功能，请主管复核工时"

    with _as_user("rev_other@test.local") as other_rev:
        other_list = other_rev.get("/api/v1/projects", params={"stage": "review"}).json()
        assert all(item["id"] != project_id for item in other_list["items"])
        assert other_rev.get(f"/api/v1/projects/{project_id}").status_code == 404

    with _as_user("rev_same@test.local") as rev_client:
        queue = rev_client.get("/api/v1/projects", params={"stage": "review"}).json()
        matched = [item for item in queue["items"] if item["id"] == project_id]
        assert len(matched) == 1
        assert matched[0]["submitted_by_name"] == "bd_rev"
        assert matched[0]["submit_comment"] == "客户确认首期 1 项核心功能，请主管复核工时"
        assert matched[0]["included_count"] == 1
        assert matched[0]["prototype_page_count"] == 0
        assert matched[0]["document_version_count"] == 0

        approved = rev_client.post(
            f"/api/v1/projects/{project_id}/reviews/{review_id}/approve",
            json={"comment": "内容与工时核对无误，批准放行"},
        )
        assert approved.status_code == 200, approved.text
        body = approved.json()
        assert body["submitted_by_name"] == "bd_rev"
        assert body["reviewed_by_name"] == "rev_same"
        assert body["submit_comment"] == "客户确认首期 1 项核心功能，请主管复核工时"
        assert body["decision_comment"] == "内容与工时核对无误，批准放行"

    roles = {r["code"]: r for r in client.get("/api/v1/rbac/roles").json()}
    bd_role_id = roles["bd"]["id"]
    patched = client.patch(
        f"/api/v1/rbac/roles/{bd_role_id}",
        json={"permissions": ["project.view", "asset.view"]},
    )
    assert patched.status_code == 200, patched.text
    assert "asset.view" in patched.json()["permissions"]

    reset = client.post(f"/api/v1/rbac/roles/{bd_role_id}/reset")
    assert reset.status_code == 200, reset.text
    assert "asset.view" not in reset.json()["permissions"]
    assert "review.submit" in reset.json()["permissions"]


def test_department_management_admin_only_and_sync(client):
    """Contract: only admins can create/rename/delete departments; rename syncs users & projects."""
    # 未创建部门直接分配成员应拦截
    bad_user = client.post(
        "/api/v1/auth/users",
        json={
            "email": "no-dept@test.local",
            "display_name": "未建部门成员",
            "password": PASSWORD,
            "role": "bd",
            "department": "不存在的部门",
        },
    )
    assert bad_user.status_code == 400
    assert bad_user.json()["error"]["code"] == "DEPARTMENT_NOT_FOUND"

    # 管理员创建部门
    dep_resp = client.post(
        "/api/v1/rbac/departments",
        json={"name": "华东一组", "description": "华东区域售前团队"},
    )
    assert dep_resp.status_code == 200, dep_resp.text
    dept_id = dep_resp.json()["id"]

    # 创建同部门商务与主管
    bd_u = client.post(
        "/api/v1/auth/users",
        json={
            "email": "dept_bd@test.local",
            "display_name": "华东商务",
            "password": PASSWORD,
            "role": "bd",
            "department": "华东一组",
        },
    )
    assert bd_u.status_code == 200, bd_u.text

    # 非管理员（bd）禁止创建、修改、删除部门
    with _as_user("dept_bd@test.local") as bd_client:
        create_denied = bd_client.post("/api/v1/rbac/departments", json={"name": "私建部门"})
        assert create_denied.status_code == 403
        patch_denied = bd_client.patch(f"/api/v1/rbac/departments/{dept_id}", json={"name": "改名"})
        assert patch_denied.status_code == 403
        assert bd_client.delete(f"/api/v1/rbac/departments/{dept_id}").status_code == 403

        prj = bd_client.post(
            "/api/v1/projects",
            json={"code": "P-DEP-SYNC", "name": "部门改名同步项目"},
        )
        assert prj.status_code == 200, prj.text
        project_id = prj.json()["id"]

    # 有成员和项目时禁止删除
    del_in_use = client.delete(f"/api/v1/rbac/departments/{dept_id}")
    assert del_in_use.status_code == 409
    assert del_in_use.json()["error"]["code"] == "DEPARTMENT_IN_USE"

    # 管理员改名，成员与项目部门同步更新
    renamed = client.patch(
        f"/api/v1/rbac/departments/{dept_id}",
        json={"name": "华东大区一组", "description": "升级大区"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "华东大区一组"
    assert renamed.json()["member_count"] == 1
    assert renamed.json()["project_count"] == 1
    assert client.get(f"/api/v1/projects/{project_id}").json()["department"] == "华东大区一组"

    # 空部门可正常删除
    empty_dep = client.post("/api/v1/rbac/departments", json={"name": "临时部门"}).json()
    assert client.delete(f"/api/v1/rbac/departments/{empty_dep['id']}").status_code == 200
