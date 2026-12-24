"""原型核心 API 契约测试（选项 C：高保真 HTML 预览、CSP/CORS、批注、修订、字段反写与离线 ZIP）。"""

from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path
from unittest import mock
from uuid import uuid4

import pytest
from app.core.actor import ROLE_ADMIN, Actor
from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import AppUser, Prototype, Tenant
from app.prototype import agent_bridge, paths
from app.services import (
    ai_config_service,
    audit_service,
    closure_review_service,
    prototype_revision_service,
)
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from fastapi.testclient import TestClient
from sqlmodel import Session, select

SAMPLE_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><title>工单管理列表</title></head>
<body>
  <header data-region="page-header"><h1>工单管理列表</h1></header>
  <section data-region="data-table"><table><tr><td>WO-2026-001</td></tr></table></section>
</body>
</html>"""


def _default_tenant_id() -> str:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        return tenant.id


def _project(client: TestClient) -> dict:
    response = client.post(
        "/api/v1/projects", json={"code": f"P-{uuid4().hex[:8]}", "name": "冷链演示项目"}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _seed_prototype_pages(proto: dict, pages: list[tuple[str, str, str]]) -> Path:
    """按服务端注入的 租户 + 项目 + 原型 id 落盘页面，返回本次落盘目录。"""
    tenant_id = _default_tenant_id()
    injected = {
        "PROTOTYPE_TENANT_ID": tenant_id,
        "PROTOTYPE_PROJECT_ID": proto["projectId"],
        "PROTOTYPE_ID": proto["id"],
    }
    with mock.patch.dict(os.environ, injected):
        assert agent_bridge.dispatch(
            {
                "action": "write_theme",
                "projectName": "冷链演示原型",
                "themeName": "冷链清冽蓝",
                "css": ":root { --brand: #0284C7; }",
                "planApproved": True,
            }
        )["ok"]
        for pid, title, module in pages:
            assert agent_bridge.dispatch(
                {
                    "action": "write_page",
                    "planApproved": True,
                    "id": pid,
                    "title": title,
                    "module": module,
                    "html": SAMPLE_HTML.replace("工单管理列表", title),
                }
            )["ok"]
    return paths.prototype_dir(tenant_id, proto["projectId"], proto["id"])


def _create(client: TestClient, name: str = "演示原型") -> dict:
    project = _project(client)
    response = client.post(
        "/api/v1/prototypes",
        json={"project_id": project["id"], "name": name},
    )
    assert response.status_code == 200, response.text
    proto = response.json()
    _seed_prototype_pages(
        proto,
        [
            ("A02", "工单管理列表", "工单管理"),
            ("M01", "司机接单", "移动端"),
            ("C01", "冷链监控大屏", "指挥中心"),
        ],
    )
    return client.get(f"/api/v1/prototypes/{proto['id']}").json()


def _login_tenant_b(client: TestClient) -> None:
    with Session(engine) as session:
        tenant = Tenant(code="tenant-b", name="租户 B")
        session.add(tenant)
        session.flush()
        session.add(
            AppUser(
                tenant_id=tenant.id,
                email="admin@tenant-b.local",
                display_name="租户 B 管理员",
                hashed_password=hash_password("b123456"),
                role="admin",
            )
        )
        session.commit()

    response = client.post(
        "/api/v1/auth/login",
        json={"tenant_code": "tenant-b", "email": "admin@tenant-b.local", "password": "b123456"},
    )
    assert response.status_code == 200, response.text
    client.headers.update({"Authorization": f"Bearer {response.json()['access_token']}"})


def test_create_prototype_requires_project(client):
    """新建原型必填项目：接口层与业务层都拦得住。"""
    from types import SimpleNamespace

    from app.core.actor import Actor
    from app.services import prototype_service
    from fastapi import HTTPException

    assert client.post("/api/v1/prototypes", json={"name": "无项目原型"}).status_code == 422
    assert (
        client.post("/api/v1/prototypes", json={"project_id": "", "name": "空项目原型"}).status_code
        == 422
    )
    blank = client.post("/api/v1/prototypes", json={"project_id": "  ", "name": "空白"})
    assert blank.status_code == 400
    assert blank.json()["error"]["code"] == "PROJECT_REQUIRED"

    project = _project(client)
    created = client.post(
        "/api/v1/prototypes", json={"project_id": project["id"], "name": "有项目原型"}
    )
    assert created.status_code == 200 and created.json()["projectId"] == project["id"]

    with Session(engine) as session:
        actor = Actor(user_id="usr_x", tenant_id=_default_tenant_id(), role="admin", name="x")
        with pytest.raises(HTTPException) as caught:
            prototype_service.create_prototype(
                session, actor, SimpleNamespace(project_id=" ", name="绕过接口的空白项目")
            )
    assert caught.value.status_code == 400
    # detail 实际是 {code, message} 字典，但 starlette 标注成了 str，用整字典相等断言
    assert caught.value.detail == {
        "code": "PROJECT_REQUIRED",
        "message": "新建原型必须选择所属项目",
    }


def test_prototype_without_project_is_invisible(client):
    """迁移前遗留的无项目草稿：目录无从推导，一律当作不存在。"""
    from app.core.actor import Actor
    from app.services import prototype_service
    from fastapi import HTTPException

    legacy = Prototype(
        id="prt_legacy", tenant_id=_default_tenant_id(), project_id="", name="旧草稿"
    )
    with Session(engine) as session:
        actor = Actor(user_id="usr_x", tenant_id=legacy.tenant_id, role="admin", name="x")
        with pytest.raises(HTTPException) as caught:
            prototype_service.require_prototype_access(session, legacy, actor)
        assert caught.value.status_code == 404
        with pytest.raises(HTTPException) as caught:
            prototype_service.dir_for(legacy)
        assert caught.value.status_code == 404
    listed = client.get("/api/v1/prototypes").json()
    assert all(item["id"] != "prt_legacy" for item in listed["items"])


def test_legacy_from_package_and_specs_endpoints_are_removed(client):
    proto = _create(client)
    assert "specs" not in proto
    assert client.post("/api/v1/prototypes/from-package", json={"name": "旧接口"}).status_code in (
        404,
        405,
    )
    assert client.get(f"/api/v1/prototypes/{proto['id']}/specs").status_code == 404


def test_preview_cookie_csp_cors_and_sandbox_isolation(client):
    prototype = _create(client)

    assert client.get(f"/prototype-viewer/{prototype['id']}").status_code == 401
    session_response = client.post(f"/api/v1/prototypes/{prototype['id']}/preview-session")
    assert session_response.status_code == 200, session_response.text
    assert "prototype_preview" in client.cookies

    viewer = client.get(f"/prototype-viewer/{prototype['id']}?annotate=1")
    assert viewer.status_code == 200
    assert 'sandbox="allow-scripts allow-forms"' in viewer.text
    assert "allow-same-origin" not in viewer.text
    assert '"annotate": true' in viewer.text

    admin = client.get(f"/prototype-admin/{prototype['id']}?annotate=1")
    assert admin.status_code == 200
    assert 'sandbox="allow-scripts allow-forms"' in admin.text
    assert '"annotate": true' in admin.text

    page_url = prototype["routes"][0]["url"]
    page = client.get(page_url)
    assert page.status_code == 200
    assert "data-page-id" in page.text
    assert "<style data-proto-theme>" in page.text
    csp = page.headers.get("content-security-policy", "")
    assert "connect-src 'none'" in csp
    assert "http://testserver" in csp
    assert "frame-src 'none'" in csp
    # 沙箱文档里 'self' 匹配为空，form-action 必须写具体 origin 才能与 allow-forms 一致
    assert "form-action http://testserver" in csp

    # /static 静态资源（FontAwesome webfonts）返回 CORS 头适配无同源沙箱
    fa = client.get("/static/vendor/fontawesome-all.min.css")
    assert fa.status_code == 200
    assert fa.headers.get("access-control-allow-origin") == "*"

    # config.js 等内部文件不通过文件路由暴露
    assert client.get(f"/prototype-files/{prototype['id']}/config.js").status_code == 404


def test_preview_csp_whitelists_forwarded_host_and_rejects_forged_header(client):
    """分端口 dev proxy / 反代：浏览器实际访问的 origin（X-Forwarded-Host）也要进白名单。"""
    prototype = _create(client)
    assert client.post(f"/api/v1/prototypes/{prototype['id']}/preview-session").status_code == 200
    page_url = prototype["routes"][0]["url"]

    forwarded = client.get(
        page_url,
        headers={"X-Forwarded-Host": "127.0.0.1:5198", "X-Forwarded-Proto": "http"},
    )
    csp = forwarded.headers.get("content-security-policy", "")
    assert "script-src http://testserver http://127.0.0.1:5198 'unsafe-inline'" in csp
    assert "form-action http://testserver http://127.0.0.1:5198" in csp

    same = client.get(
        page_url, headers={"X-Forwarded-Host": "testserver", "X-Forwarded-Proto": "https"}
    )
    same_csp = same.headers.get("content-security-policy", "")
    assert "http://testserver https://testserver" in same_csp

    forged = client.get(page_url, headers={"X-Forwarded-Host": "evil.example; script-src *"})
    assert "evil.example" not in forged.headers.get("content-security-policy", "")


def test_download_zip_ships_offline_index_and_vendor(client):
    prototype = _create(client)
    resp = client.get(f"/api/v1/prototypes/{prototype['id']}/download-zip")
    assert resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        names = set(zf.namelist())
        assert any(n.endswith("/index.html") for n in names)
        assert any(n.endswith("/assets/annotate.js") for n in names)
        assert any(n.endswith("/assets/shell-bridge.js") for n in names)
        assert any(n.endswith("/assets/vendor/echarts.min.js") for n in names)
        assert any(n.endswith("/pages/theme.css") for n in names)


def test_tenant_cannot_see_another_tenants_prototype(client):
    prototype = _create(client)
    with TestClient(app) as tenant_b:
        _login_tenant_b(tenant_b)
        assert tenant_b.get(f"/api/v1/prototypes/{prototype['id']}").status_code == 404
        assert (
            tenant_b.post(f"/api/v1/prototypes/{prototype['id']}/preview-session").status_code
            == 404
        )


def test_annotations_crud(client):
    prototype = _create(client)
    created = client.post(
        f"/api/v1/prototypes/{prototype['id']}/annotations",
        json={"page_id": "A02", "selector": '[data-region="data-table"]', "note": "加一列冷链温度"},
    )
    assert created.status_code == 200, created.text
    annotation_id = created.json()["id"]

    listed = client.get(f"/api/v1/prototypes/{prototype['id']}/annotations")
    assert [item["id"] for item in listed.json()["annotations"]] == [annotation_id]

    updated = client.patch(
        f"/api/v1/prototypes/{prototype['id']}/annotations/{annotation_id}",
        json={"status": "resolved", "note": "已处理"},
    )
    assert updated.status_code == 200 and updated.json()["status"] == "resolved"

    assert (
        client.delete(
            f"/api/v1/prototypes/{prototype['id']}/annotations/{annotation_id}"
        ).status_code
        == 200
    )
    assert client.get(f"/api/v1/prototypes/{prototype['id']}/annotations").json() == {
        "annotations": []
    }


def test_rename_and_delete_prototype(client):
    prototype = _create(client, name="改名前")
    prototype_id = prototype["id"]
    renamed = client.patch(f"/api/v1/prototypes/{prototype_id}", json={"name": "改名后"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "改名后"
    assert client.delete(f"/api/v1/prototypes/{prototype_id}").status_code == 200
    assert client.get(f"/api/v1/prototypes/{prototype_id}").status_code == 404


def test_revise_endpoint_calls_agent_and_resolves_annotation(client, monkeypatch):
    prototype = _create(client)
    pid = prototype["id"]
    ann = client.post(
        f"/api/v1/prototypes/{pid}/annotations",
        json={"page_id": "A02", "selector": '[data-region="data-table"]', "note": "新增温层列"},
    ).json()

    monkeypatch.setattr(ai_config_service, "model_available", lambda *_a, **_kw: (True, ""))
    monkeypatch.setattr(
        prototype_revision_service,
        "invoke_agent_revise",
        lambda *_a, **_kw: {"pageId": "A02", "changed": True, "summary": "已加温层列"},
    )
    resp = client.post(
        f"/api/v1/prototypes/{pid}/revise",
        json={
            "pageId": "A02",
            "scope": "region",
            "selector": '[data-region="data-table"]',
            "instruction": "新增温层列",
            "annotationIds": [ann["id"]],
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["changed"] is True
    after_anns = client.get(f"/api/v1/prototypes/{pid}/annotations").json()["annotations"]
    assert after_anns[0]["status"] == "resolved"


def test_revise_form_field_writes_requirement_and_rolls_back_on_ai_error(
    client, atom_payload, monkeypatch
):
    project = _project(client)
    atom = client.post("/api/v1/atoms", json=atom_payload).json()
    req = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "REQ-F1",
            "name": "商品登记",
            "atom_version_id": atom["current_version"]["id"],
            "terminal": "管理后台",
        },
    ).json()
    proto = client.post(
        "/api/v1/prototypes", json={"project_id": project["id"], "name": "字段反写原型"}
    ).json()
    proto_root = _seed_prototype_pages(proto, [("A01", "商品登记", "商品")])
    a01_file = proto_root / "pages" / "admin" / "a01.html"
    before_bytes = a01_file.read_bytes()

    monkeypatch.setattr(ai_config_service, "model_available", lambda *_a, **_kw: (True, ""))

    # 1. AI 修订失败时必须回滚 DB 与原 HTML
    def _fail_revise(*_a, **_kw):
        a01_file.write_text("CORRUPTED", encoding="utf-8")
        raise RuntimeError("synthetic ai failure")

    monkeypatch.setattr(prototype_revision_service, "invoke_agent_revise", _fail_revise)
    with pytest.raises(RuntimeError, match="synthetic ai failure"):
        client.post(
            f"/api/v1/prototypes/{proto['id']}/pages/A01/fields",
            json={
                "requirement_id": req["id"],
                "name": "冷链温层",
                "description": "冷冻/冷藏",
                "required": True,
            },
        )
    assert a01_file.read_bytes() == before_bytes

    # 2. AI 修订成功时同步写入 requirement.project_rules
    monkeypatch.setattr(
        prototype_revision_service,
        "invoke_agent_revise",
        lambda *_a, **_kw: {"pageId": "A01", "changed": True},
    )
    ok_resp = client.post(
        f"/api/v1/prototypes/{proto['id']}/pages/A01/fields",
        json={
            "requirement_id": req["id"],
            "name": "冷链温层",
            "description": "冷冻/冷藏",
            "required": True,
        },
    )
    assert ok_resp.status_code == 200, ok_resp.text
    assert ok_resp.json()["revision"] == 2
    proj_detail = client.get(f"/api/v1/projects/{project['id']}").json()
    target_req = next(r for r in proj_detail["requirements"] if r["id"] == req["id"])
    field_rules = [r for r in target_req["project_rules"] if r.get("kind") == "prototype_fields"]
    assert field_rules and "冷链温层" in field_rules[0]["fields"]


def test_project_package_and_run_approval_endpoint_validation(client, atom_payload, monkeypatch):
    project = _project(client)
    atom = client.post("/api/v1/atoms", json=atom_payload).json()
    client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={
            "code": "REQ-1",
            "name": "订单退款",
            "atom_version_id": atom["current_version"]["id"],
            "terminal": "管理后台",
        },
    )
    package = client.get(f"/api/v1/projects/{project['id']}/prototype-package")
    assert package.status_code == 200
    assert package.json()["schema"] == "prototype-package/1"

    monkeypatch.setattr(ai_config_service, "model_available", lambda *_a, **_kw: (True, ""))
    with Session(engine) as session:
        actor = Actor(user_id="dev-admin", tenant_id=_default_tenant_id(), role=ROLE_ADMIN)
        scope = closure_review_service.build_scope(session, actor, project["id"])
        session.add(
            audit_service.record(
                session,
                actor,
                object_type=CLOSURE_REVIEW_OBJECT_TYPE,
                object_id=project["id"],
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
    proto = client.post(
        "/api/v1/prototypes", json={"project_id": project["id"], "name": "运行测试原型"}
    ).json()
    run = client.post(
        f"/api/v1/prototypes/{proto['id']}/runs",
        json={"mode": "generate", "prompt": "做一个订单管理后台"},
    )
    assert run.status_code == 200, run.text
    run_id = run.json()["id"]
    # generate run 自动挂载了项目结构化需求上下文
    assert run.json()["plan"].get("packageContext")

    # 拒绝中文非法端名
    bad_approve = client.post(
        f"/api/v1/prototypes/{proto['id']}/runs/{run_id}/approve",
        json={"pages": ["A01"], "endpoints": ["PC后台"]},
    )
    assert bad_approve.status_code == 400
    assert bad_approve.json()["error"]["code"] == "INVALID_ENDPOINT"

    # 未审批不能执行
    blocked = client.post(f"/api/v1/prototypes/{proto['id']}/runs/{run_id}/execute")
    assert blocked.status_code == 400
    assert blocked.json()["error"]["code"] == "RUN_NOT_APPROVED"

    approved = client.post(
        f"/api/v1/prototypes/{proto['id']}/runs/{run_id}/approve",
        json={"pages": ["A01"], "endpoints": ["admin"]},
    )
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    runs_list = client.get(f"/api/v1/prototypes/{proto['id']}/runs")
    assert runs_list.status_code == 200
    assert runs_list.json()["items"][0]["id"] == run_id
