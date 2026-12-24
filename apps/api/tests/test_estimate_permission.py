"""Contract tests: 需求工时只能由 AI 生成，或由组长/评审负责人与系统管理员手工维护。

每条用例保护一条契约：
- 商务（bd）新增库外共创功能时不能自己填工时；
- 工时为空时任何能访问项目的人都能触发 AI 回填；
- 已有工时再生成等同改工时，必须持有 estimate.edit；
- 标准功能工时由资产库决定，不支持 AI 估算；
- 模型给出不可用结果时不写库，需求保持「待 AI 生成」。
"""

from contextlib import contextmanager
from typing import Any, cast

from app.core.actor import Actor
from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import AppUser, AuditEvent, Project, Tenant
from app.schemas.atom import ProjectRequirementCreate
from app.services import ai_estimate_service, ai_requirement_service, project_service
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlmodel import Session, select

PASSWORD = "estimate123"
DEPARTMENT = "产品部"
HOURS = {"product": 2, "design": 2, "frontend": 8, "backend": 12, "test": 4}


def _tenant(session: Session) -> Tenant:
    return session.exec(select(Tenant).where(Tenant.code == "default")).one()


def _create_user(session: Session, email: str, role: str, department: str | None) -> AppUser:
    user = AppUser(
        tenant_id=_tenant(session).id,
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


def _project(client: TestClient, code: str, department: str | None = None) -> dict:
    payload = {"code": code, "name": f"{code} 工时门禁项目", "industry": "生鲜冷链"}
    if department:
        payload["department"] = department
    resp = client.post("/api/v1/projects", json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _greenfield(
    client: TestClient, project_id: str, name: str = "冷链异常温度实时短信告警", estimate=None
):
    payload = {
        "origin": "greenfield",
        "name": name,
        "custom_module_path": "冷链监控 / 异常预警",
        "description": "温度超阈值时向值班人发短信并记录处置过程。",
        "priority": "P1",
        "terminal": "司机端小程序",
    }
    if estimate is not None:
        payload["estimate"] = estimate
    return client.post(f"/api/v1/projects/{project_id}/requirements", json=payload)


def _ai_url(project_id: str, requirement_id: str) -> str:
    return f"/api/v1/projects/{project_id}/requirements/{requirement_id}/ai-estimate"


def _fake_estimate(estimate, reason: str = "同类告警功能常规复杂度", model: str = "test/model"):
    def _invoke(payload):
        return {"ok": True, "model": model, "data": {"estimate": estimate, "reason": reason}}

    return _invoke


def _published_atom_version(client: TestClient, code: str = "REQ-EST-STD") -> str:
    created = client.post(
        "/api/v1/atoms",
        json={
            "code": code,
            "name": "工时门禁标准功能",
            "statement": "用于验证标准功能工时由资产库决定。",
            "module_path": "售前/工时门禁",
            "scope": {"terminals": ["管理后台"], "roles": ["管理员"]},
            "rules": ["规则一"],
            "estimate": {"product": 2, "design": 1, "frontend": 2, "backend": 3, "test": 2},
            "acceptance": [{"scenario": "主流程", "then": "通过", "category": "main"}],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["current_version"]["id"]
    published = client.post(f"/api/v1/atoms/versions/{version_id}/publish")
    assert published.status_code == 200, published.text
    return version_id


def test_bd_cannot_hand_enter_hours_when_creating(bd_client):
    """契约：商务新增库外共创功能时不能自己填工时，不带工时则可入库。"""
    project = _project(bd_client, "P-EST-BD-CREATE")

    denied = _greenfield(bd_client, project["id"], estimate=HOURS)
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["code"] == "ESTIMATE_EDIT_FORBIDDEN"

    allowed = _greenfield(bd_client, project["id"], name="不带工时的告警功能")
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["estimate"] == {}


def test_bd_cannot_patch_hours_but_can_patch_name(bd_client):
    """契约：商务改名称可以过，改工时被拒。"""
    project = _project(bd_client, "P-EST-BD-PATCH")
    requirement = _greenfield(bd_client, project["id"]).json()
    url = f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}"

    denied = bd_client.patch(url, json={"estimate": HOURS})
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["code"] == "ESTIMATE_EDIT_FORBIDDEN"

    renamed = bd_client.patch(url, json={"name": "改名后的告警功能"})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "改名后的告警功能"
    assert renamed.json()["estimate"] == {}


def test_reviewer_and_admin_can_maintain_hours(client):
    """契约：组长/评审负责人与系统管理员可以手工维护工时。"""
    project = _project(client, "P-EST-EDIT", department=DEPARTMENT)
    requirement = _greenfield(client, project["id"]).json()
    url = f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}"
    with Session(engine) as session:
        _create_user(session, "est-reviewer@test.local", "reviewer", DEPARTMENT)

    with _as_user("est-reviewer@test.local") as reviewer:
        ok = reviewer.patch(url, json={"estimate": HOURS})
        assert ok.status_code == 200, ok.text
        assert ok.json()["estimate"]["backend"] == 12.0

    admin_ok = client.patch(url, json={"estimate": {**HOURS, "backend": 16}})
    assert admin_ok.status_code == 200, admin_ok.text
    assert admin_ok.json()["estimate"]["backend"] == 16.0


def test_ai_estimate_fills_empty_hours_and_audits(bd_client, monkeypatch):
    """契约：工时为空时商务可触发 AI 回填，只保留五岗位并留下审计。"""
    project = _project(bd_client, "P-EST-AI")
    requirement = _greenfield(bd_client, project["id"]).json()
    captured: dict = {}

    def _invoke(payload):
        captured.update(payload)
        return {
            "ok": True,
            "model": "test/model",
            "data": {
                "estimate": {**HOURS, "extra": 99},
                "reason": "同类告警功能常规复杂度",
            },
        }

    monkeypatch.setattr(ai_estimate_service, "_invoke_estimate", _invoke)
    resp = bd_client.post(_ai_url(project["id"], requirement["id"]))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["estimate"] == {
        "product": 2.0,
        "design": 2.0,
        "frontend": 8.0,
        "backend": 12.0,
        "test": 4.0,
    }
    assert body["estimate_total"] == 28.0
    assert body["reason"] == "同类告警功能常规复杂度"
    assert captured["project"]["code"] == "P-EST-AI"
    assert captured["requirement"]["name"] == requirement["name"]
    assert captured["requirement"]["module_path"] == "冷链监控 / 异常预警"

    detail = bd_client.get(f"/api/v1/projects/{project['id']}").json()
    assert detail["total_hours"] == 28.0

    with Session(engine) as session:
        events = list(
            session.exec(
                select(AuditEvent).where(
                    AuditEvent.object_id == requirement["id"],
                    AuditEvent.action == "estimate_ai_generated",
                )
            ).all()
        )
    assert len(events) == 1
    event = events[0]
    # 审计事件的 before/after 由服务端写入，契约上必非空。
    assert event.after is not None
    assert event.after["estimate_total"] == 28.0
    assert event.before is not None
    assert event.before["estimate"] == {}


def test_ai_estimate_rejects_standard_requirement(client, monkeypatch):
    """契约：标准功能工时由资产库决定，不支持 AI 估算，且不调模型。"""
    version_id = _published_atom_version(client)
    project = _project(client, "P-EST-STD", department=DEPARTMENT)
    created = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={"code": "R-EST-STD", "atom_version_id": version_id},
    )
    assert created.status_code == 200, created.text
    called: list = []
    monkeypatch.setattr(
        ai_estimate_service,
        "_invoke_estimate",
        lambda payload: called.append(payload) or {"ok": True, "data": {"estimate": HOURS}},
    )
    resp = client.post(_ai_url(project["id"], created.json()["id"]))
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "ESTIMATE_NOT_SUPPORTED"
    assert called == []


def test_bd_cannot_use_ai_to_overwrite_existing_hours(client, bd_client, monkeypatch):
    """契约：AI 不是绕过人工门禁的后门——已有工时再生成需要 estimate.edit。"""
    project = _project(bd_client, "P-EST-REGEN")
    requirement = _greenfield(client, project["id"]).json()
    filled = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{requirement['id']}",
        json={"estimate": HOURS},
    )
    assert filled.status_code == 200, filled.text

    called: list = []
    monkeypatch.setattr(
        ai_estimate_service,
        "_invoke_estimate",
        lambda payload: (
            called.append(payload) or {"ok": True, "data": {"estimate": {"backend": 1}}}
        ),
    )
    denied = bd_client.post(_ai_url(project["id"], requirement["id"]))
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["code"] == "ESTIMATE_EDIT_FORBIDDEN"
    assert called == []


def test_reviewer_can_regenerate_hours_with_ai(client, monkeypatch):
    """契约：组长/评审负责人可以让 AI 重新生成已有工时。"""
    project = _project(client, "P-EST-REGEN-OK", department=DEPARTMENT)
    requirement = _greenfield(client, project["id"], estimate=HOURS).json()
    with Session(engine) as session:
        _create_user(session, "est-reviewer-regen@test.local", "reviewer", DEPARTMENT)
    monkeypatch.setattr(
        ai_estimate_service,
        "_invoke_estimate",
        _fake_estimate({"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1}),
    )
    with _as_user("est-reviewer-regen@test.local") as reviewer:
        resp = reviewer.post(_ai_url(project["id"], requirement["id"]))
        assert resp.status_code == 200, resp.text
        assert resp.json()["estimate"] == {
            "product": 1.0,
            "design": 1.0,
            "frontend": 2.0,
            "backend": 2.0,
            "test": 1.0,
        }
        assert resp.json()["estimate_total"] == 7.0


def test_ai_estimate_rejects_unusable_model_output_without_writing(client, monkeypatch):
    """契约：模型给离谱值或不可用值时不写库，需求保持「待 AI 生成」。"""
    project = _project(client, "P-EST-GUARD", department=DEPARTMENT)
    requirement = _greenfield(client, project["id"]).json()
    url = _ai_url(project["id"], requirement["id"])

    monkeypatch.setattr(ai_estimate_service, "_invoke_estimate", _fake_estimate({"backend": 9999}))
    absurd = client.post(url)
    assert absurd.status_code == 502, absurd.text
    assert absurd.json()["error"]["code"] == "MODEL_UNAVAILABLE"

    monkeypatch.setattr(
        ai_estimate_service,
        "_invoke_estimate",
        _fake_estimate({"backend": -4, "product": "8", "design": None}),
    )
    unusable = client.post(url)
    assert unusable.status_code == 502, unusable.text
    assert unusable.json()["error"]["code"] == "MODEL_UNAVAILABLE"

    row = next(
        item
        for item in client.get(f"/api/v1/projects/{project['id']}").json()["requirements"]
        if item["id"] == requirement["id"]
    )
    assert row["estimate"] == {}
    assert row["estimate_total"] == 0.0


def test_ai_estimate_requires_project_access(client, bd_client, monkeypatch):
    """契约：看不到项目的人不能触发 AI 估算，模型也不会被调用。"""
    project = _project(client, "P-EST-FOREIGN", department=DEPARTMENT)
    requirement = _greenfield(client, project["id"]).json()
    called: list = []
    monkeypatch.setattr(
        ai_estimate_service,
        "_invoke_estimate",
        lambda payload: called.append(payload) or {"ok": True, "data": {"estimate": HOURS}},
    )
    resp = bd_client.post(_ai_url(project["id"], requirement["id"]))
    assert resp.status_code == 404, resp.text
    assert called == []


def test_auth_me_exposes_roles_and_permissions(client, bd_client):
    """契约：/auth/me 返回角色与权限集合，前端据此门禁工时编辑入口。"""
    admin_me = client.get("/api/v1/auth/me").json()
    assert "admin" in admin_me["roles"]
    assert "estimate.edit" in admin_me["permissions"]

    bd_me = bd_client.get("/api/v1/auth/me").json()
    assert bd_me["roles"] == ["bd"]
    assert "estimate.edit" not in bd_me["permissions"]


def test_agent_source_creation_is_exempt_from_manual_hours_gate(client):
    """契约：AI 采纳路径（source=agent）自带工时，不受人工工时门禁影响。"""
    with Session(engine) as session:
        tenant = _tenant(session)
        bd_user = _create_user(session, "est-agent-bd@test.local", "bd", None)
        project = Project(
            tenant_id=tenant.id,
            code="P-EST-AGENT",
            name="AI 采纳工时项目",
            owner_id=bd_user.id,
            created_by=bd_user.id,
            stage="lead",
        )
        session.add(project)
        session.commit()
        session.refresh(project)
        actor = Actor(user_id=bd_user.id, tenant_id=tenant.id, role="bd")

        try:
            project_service.add_requirement(
                session,
                actor,
                project.id,
                ProjectRequirementCreate(
                    origin="greenfield",
                    name="手工带工时功能",
                    estimate={"backend": 8},
                    source="manual",
                ),
            )
        except HTTPException as exc:
            assert exc.status_code == 403
            assert cast(dict[str, Any], exc.detail)["code"] == "ESTIMATE_EDIT_FORBIDDEN"
        else:
            raise AssertionError("手工带工时应当被拒绝")

        created = project_service.add_requirement(
            session,
            actor,
            project.id,
            ProjectRequirementCreate(
                origin="greenfield",
                name="AI 采纳带工时功能",
                estimate={"backend": 8},
                source="agent",
            ),
        )
        assert created.estimate == {"backend": 8.0}


def _chat(client: TestClient, monkeypatch, project_id: str, message: str, data: dict) -> dict:
    monkeypatch.setattr(
        ai_requirement_service,
        "_invoke_agent",
        lambda _payload: {"ok": True, "model": "test-model", "data": data},
    )
    response = client.post(
        "/api/v1/agent/chat", json={"project_id": project_id, "message": message}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _feature(name: str, **over) -> dict:
    base = {
        "module_l1": "商品管理",
        "module_l2": "",
        "name": name,
        "origin": "greenfield",
        "priority": "P1",
        "terminal": "管理后台",
        "role": "商品管理员",
        "layer": "frontend",
        "page": f"{name}列表页",
        "acceptance": [f"{name}保存后列表显示最新内容"],
        "description": f"{name}说明",
        "estimate": {"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1},
    }
    base.update(over)
    return base


def _review(client: TestClient, candidate_id: str):
    return client.post(
        f"/api/v1/agent/candidates/{candidate_id}/review",
        json={"decision": "approve", "force": True},
    )


def _bootstrap_requirement(client: TestClient, monkeypatch, project_id: str) -> dict:
    """跑一轮装配并自动入表，得到一条带 AI 工时的库外共创需求。"""
    first = _chat(
        client,
        monkeypatch,
        project_id,
        "做一个门店报货系统",
        {"reply": "已建盘", "questions": [], "system_features": [_feature("新增商品")]},
    )
    assert first["candidates"][0]["status"] == "approved"
    detail = client.get(f"/api/v1/projects/{project_id}").json()
    return detail["requirements"][0]


def test_bd_cannot_approve_ai_hours_change_on_existing_requirement(client, bd_client, monkeypatch):
    """契约：商务不能借采纳 AI 修改提议改写已有工时；持有 estimate.edit 的人可以。"""
    project = _project(bd_client, "P-EST-AI-CHANGE")
    target = _bootstrap_requirement(client, monkeypatch, project["id"])
    assert target["estimate_total"] == 7.0

    update = _chat(
        client,
        monkeypatch,
        project["id"],
        "新增商品要带规格",
        {
            "reply": "改一下",
            "questions": [],
            "system_features": [
                _feature(
                    "新增商品（含规格）",
                    op="update",
                    target_code=target["code"],
                    priority="P0",
                    estimate={
                        "product": 2,
                        "design": 2,
                        "frontend": 4,
                        "backend": 4,
                        "test": 2,
                    },
                )
            ],
        },
    )
    candidate_id = update["candidates"][0]["id"]

    denied = _review(bd_client, candidate_id)
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["code"] == "ESTIMATE_EDIT_FORBIDDEN"
    unchanged = client.get(f"/api/v1/projects/{project['id']}").json()["requirements"][0]
    assert unchanged["estimate_total"] == 7.0
    assert unchanged["name"] == "新增商品"

    allowed = _review(client, candidate_id)
    assert allowed.status_code == 200, allowed.text
    changed = client.get(f"/api/v1/projects/{project['id']}").json()["requirements"][0]
    assert changed["estimate_total"] == 14.0
    assert changed["name"] == "新增商品（含规格）"


def test_bd_can_approve_ai_update_that_keeps_hours(client, bd_client, monkeypatch):
    """契约：AI 修改提议不改工时（只改名称等）时，商务照常可以采纳。"""
    project = _project(bd_client, "P-EST-AI-NOHOURS")
    target = _bootstrap_requirement(client, monkeypatch, project["id"])

    update = _chat(
        client,
        monkeypatch,
        project["id"],
        "新增商品改个名字",
        {
            "reply": "改一下",
            "questions": [],
            "system_features": [
                _feature(
                    "新增商品（改名）",
                    op="update",
                    target_code=target["code"],
                )
            ],
        },
    )
    approved = _review(bd_client, update["candidates"][0]["id"])
    assert approved.status_code == 200, approved.text
    row = client.get(f"/api/v1/projects/{project['id']}").json()["requirements"][0]
    assert row["name"] == "新增商品（改名）"
    assert row["estimate_total"] == 7.0
