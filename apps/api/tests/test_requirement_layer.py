"""AI 产出实现分层、所属页面与后端依赖的契约测试。

保护三条用户可见承诺：
1. 模型给出的分层信息原样落到候选与需求上，页面清单据此组织；
2. 模型没给或给了非法值时整轮打回，不许编造也不许留空兜底；
3. 人工可以在需求上纠正分层与页面（AI 提议、人工门禁）。
"""

from typing import Any

from app.core.actor import Actor
from app.core.config import settings
from app.core.db import engine
from app.models import AppUser, ProjectRequirement
from app.services import ai_requirement_service, ai_requirement_tools
from sqlmodel import Session, select


def _project(client) -> dict:
    response = client.post("/api/v1/projects", json={"code": "P-LAYER", "name": "分层装配"})
    assert response.status_code == 200, response.text
    return response.json()


def _chat(client, monkeypatch, project_id: str, message: str, data: dict[str, Any]) -> dict:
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


def _requirement(project_id: str, name: str | None = None) -> ProjectRequirement:
    with Session(engine) as session:
        statement = select(ProjectRequirement).where(ProjectRequirement.project_id == project_id)
        if name is not None:
            statement = statement.where(ProjectRequirement.name == name)
        return session.exec(statement).one()


def _feature(**over: Any) -> dict:
    base = {
        "module_l1": "医保便民查询",
        "module_l2": "办事指南",
        "name": "医保办事指南展示",
        "origin": "greenfield",
        "priority": "P1",
        "description": "按事项展示办理条件与材料清单",
        "terminal": "微信小程序",
        "role": "参保用户",
        "layer": "frontend",
        "page": "办事指南列表页",
        "acceptance": ["打开办事指南列表页可见办理条件与材料清单"],
        "estimate": {"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1},
    }
    base.update(over)
    return base


def test_model_layer_page_and_dependencies_reach_the_requirement(client, monkeypatch):
    """模型给出的实现层、所属页面与后端依赖必须落到候选并随采纳写进需求。"""
    project = _project(client)
    first = _chat(
        client,
        monkeypatch,
        project["id"],
        "做一个医保小程序",
        {
            "reply": "已建盘",
            "questions": [],
            "system_features": [
                _feature(
                    terminal="微信小程序",
                    role="参保用户",
                    layer="frontend",
                    page="办事指南列表页",
                    backend_dependencies=["医保目录数据同步"],
                )
            ],
        },
    )
    candidate = first["candidates"][0]
    config = candidate["proposed_config"]
    assert config["layer"] == "frontend"
    assert config["page_name"] == "办事指南列表页"
    assert config["backend_dependencies"] == ["医保目录数据同步"]
    assert candidate["status"] == "approved"

    row = _requirement(project["id"])
    assert row.layer == "frontend"
    assert row.page_name == "办事指南列表页"
    assert row.backend_dependencies == ["医保目录数据同步"]
    assert row.terminal == "微信小程序"
    assert row.role == "参保用户"


def test_backend_capability_without_page_is_kept(client, monkeypatch):
    """纯后端能力允许没有页面，但必须标成 backend，页面清单据此挂到后端能力节点。"""
    project = _project(client)
    first = _chat(
        client,
        monkeypatch,
        project["id"],
        "要跟医保局对接目录",
        {
            "reply": "已建盘",
            "questions": [],
            "system_features": [
                _feature(
                    name="医保目录数据同步",
                    module_l1="数据对接",
                    module_l2="",
                    terminal="PC Web 管理后台",
                    layer="backend",
                    page="",
                    backend_dependencies=[],
                )
            ],
        },
    )
    assert first["candidates"][0]["status"] == "approved"
    row = _requirement(project["id"])
    assert row.layer == "backend"
    assert row.page_name is None
    assert row.backend_dependencies == []


def test_invalid_or_missing_layer_is_rejected(client, monkeypatch):
    """模型给了非法层名或没给时整轮打回，不许编造也不许留空兜底。"""
    project = _project(client)
    cases = (
        {"name": "关键词搜索", "layer": "fullstack"},
        {"name": "轮播图展示与跳转", "layer": ""},
    )
    for over in cases:
        monkeypatch.setattr(
            ai_requirement_service,
            "_invoke_agent",
            lambda _payload, over=over: {
                "ok": True,
                "model": "test-model",
                "data": {
                    "reply": "已建盘",
                    "questions": [],
                    "system_features": [_feature(**over)],
                },
            },
        )
        response = client.post(
            "/api/v1/agent/chat",
            json={"project_id": project["id"], "message": "做一个医保小程序"},
        )
        assert response.status_code == 502, response.text
        assert "layer" in response.json()["error"]["message"]
    assert client.get(f"/api/v1/projects/{project['id']}").json()["requirements"] == []


def test_frontend_feature_without_page_is_rejected(client, monkeypatch):
    """前端功能必须写清所属页面，且不能拿项目名或模块名顶替。"""
    project = _project(client)
    for page in ("", "分层装配", "医保便民查询"):
        monkeypatch.setattr(
            ai_requirement_service,
            "_invoke_agent",
            lambda _payload, page=page: {
                "ok": True,
                "model": "test-model",
                "data": {
                    "reply": "已建盘",
                    "questions": [],
                    "system_features": [_feature(page=page)],
                },
            },
        )
        response = client.post(
            "/api/v1/agent/chat",
            json={"project_id": project["id"], "message": "做一个医保小程序"},
        )
        assert response.status_code == 502, response.text
        assert "页面" in response.json()["error"]["message"]


def test_human_can_correct_layer_and_page(client, monkeypatch):
    """AI 提议、人工门禁：人工可以直接改需求的实现层与所属页面。"""
    project = _project(client)
    first = _chat(
        client,
        monkeypatch,
        project["id"],
        "做一个医保小程序",
        {
            "reply": "已建盘",
            "questions": [],
            "system_features": [_feature(layer="frontend", page="办事指南列表页")],
        },
    )
    assert first["candidates"][0]["status"] == "approved"
    row = _requirement(project["id"])

    response = client.patch(
        f"/api/v1/projects/{project['id']}/requirements/{row.id}",
        json={"layer": "both", "page_name": "办事指南首页"},
    )
    assert response.status_code == 200, response.text

    updated = _requirement(project["id"])
    assert updated.layer == "both"
    assert updated.page_name == "办事指南首页"


def test_existing_requirements_expose_layer_to_the_model(client, monkeypatch):
    """已纳入需求的分层与页面要能被模型按需查到，否则它无法判断哪些页面已覆盖。"""
    project = _project(client)
    first = _chat(
        client,
        monkeypatch,
        project["id"],
        "做一个医保小程序",
        {
            "reply": "已建盘",
            "questions": [],
            "system_features": [_feature(layer="frontend", page="办事指南列表页")],
        },
    )
    assert first["candidates"][0]["status"] == "approved"

    captured: dict[str, Any] = {}

    def _capture(payload: dict[str, Any]) -> dict[str, Any]:
        captured.update(payload)
        return {"ok": True, "model": "test-model", "data": {"reply": "好", "questions": []}}

    monkeypatch.setattr(ai_requirement_service, "_invoke_agent", _capture)
    response = client.post(
        "/api/v1/agent/chat",
        json={"project_id": project["id"], "message": "再加一个药品目录"},
    )
    assert response.status_code == 200, response.text

    # 初始 payload 已瘦身：全量需求明细改由 inspect_project_scope 按需提供。
    assert "办事指南" not in str(captured)
    with Session(engine) as session:
        user = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        actor = Actor(user_id=user.id, tenant_id=user.tenant_id, role="admin")
        scope = ai_requirement_tools.inspect_project_scope(session, actor, project["id"])
    rows = scope["requirements"]
    assert rows[0]["layer"] == "frontend"
    assert rows[0]["page_name"] == "办事指南列表页"
    assert rows[0]["backend_dependencies"] == []
