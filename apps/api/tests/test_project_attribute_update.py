"""项目基础属性（名称、行业、端点、技术栈、项目简介）更新与落库测试。"""

from __future__ import annotations

from app.core.actor import ROLE_ADMIN, Actor
from app.core.db import engine
from app.models import Tenant
from app.services import audit_service, closure_review_service
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from sqlmodel import Session, select


def _pass_closure(project_id: str) -> None:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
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


def _create_project(client, code: str = "P-ATTR-001") -> dict:
    response = client.post(
        "/api/v1/projects",
        json={
            "code": code,
            "name": "初始项目名称",
            "industry": "零售电商",
            "endpoints": ["PC Web 管理后台", "微信小程序"],
            "tech_stack": ["PHP", "Uni-app", "Vue 3"],
            "initial_brief": "初始项目简介",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_update_project_persists_endpoints_tech_stack_and_brief(client):
    """修改项目名称、行业、适用端点、技术栈与项目简介必须真实落库并在详情可读。"""
    created = _create_project(client, "P-ATTR-PERSIST")
    pid = created["id"]

    patch_resp = client.patch(
        f"/api/v1/projects/{pid}",
        json={
            "name": "修订后的冷链订货系统",
            "industry": "生鲜冷链与供应链",
            "endpoints": ["PC Web 管理后台", "客户 H5", "客户 H5", "  "],
            "tech_stack": ["Go", "React", "原生双端", "Go"],
            "initial_brief": "修订简介\n【已确认项目口径】按门店隔离数据",
        },
    )
    assert patch_resp.status_code == 200, patch_resp.text
    patched = patch_resp.json()
    assert patched["name"] == "修订后的冷链订货系统"
    assert patched["industry"] == "生鲜冷链与供应链"
    assert patched["endpoints"] == ["PC Web 管理后台", "客户 H5"]
    assert patched["tech_stack"] == ["Go", "React", "原生双端"]
    assert patched["initial_brief"] == "修订简介\n【已确认项目口径】按门店隔离数据"

    detail_resp = client.get(f"/api/v1/projects/{pid}")
    assert detail_resp.status_code == 200, detail_resp.text
    detail = detail_resp.json()
    assert detail["name"] == "修订后的冷链订货系统"
    assert detail["industry"] == "生鲜冷链与供应链"
    assert detail["endpoints"] == ["PC Web 管理后台", "客户 H5"]
    assert detail["tech_stack"] == ["Go", "React", "原生双端"]
    assert detail["initial_brief"] == "修订简介\n【已确认项目口径】按门店隔离数据"


def test_update_project_rejects_blank_name_and_locked_project(client):
    """空白项目名必须拦截；已锁版项目不允许修改端点或技术栈。"""
    created = _create_project(client, "P-ATTR-GUARD")
    pid = created["id"]

    blank_resp = client.patch(f"/api/v1/projects/{pid}", json={"name": "   "})
    assert blank_resp.status_code == 400

    # 先加一条需求并提交锁版送审，验证真实锁版态会拦截属性编辑
    add_req = client.post(
        f"/api/v1/projects/{pid}/requirements",
        json={"name": "基础登录", "origin": "greenfield", "estimate": {"backend": 4}},
    )
    assert add_req.status_code == 200, add_req.text
    _pass_closure(pid)
    submit_rev = client.post(f"/api/v1/projects/{pid}/reviews", json={"comment": "送审锁版"})
    assert submit_rev.status_code == 200, submit_rev.text

    locked_resp = client.patch(
        f"/api/v1/projects/{pid}",
        json={"endpoints": ["数据大屏"], "tech_stack": ["Java (Spring Boot)"]},
    )
    assert locked_resp.status_code == 409


def test_update_project_syncs_requirement_terminals_when_requested(client):
    """修改项目适用端点并勾选同步时，旧需求的过时终端应一键同步为新端点。"""
    created = _create_project(client, "P-ATTR-SYNC")
    pid = created["id"]
    req_resp = client.post(
        f"/api/v1/projects/{pid}/requirements",
        json={"name": "鸡蛋售价展示页", "origin": "greenfield", "terminal": "微信小程序"},
    )
    assert req_resp.status_code == 200, req_resp.text

    patch_resp = client.patch(
        f"/api/v1/projects/{pid}",
        json={"endpoints": ["客户 H5"], "sync_requirement_terminals": True},
    )
    assert patch_resp.status_code == 200, patch_resp.text

    detail = client.get(f"/api/v1/projects/{pid}").json()
    assert detail["endpoints"] == ["客户 H5"]
    assert detail["requirements"][0]["terminal"] == "客户 H5"
