"""原型预生成骨架屏、staging 实时预览、SSE 逐页事件与 /prototype-mobile 路由测试。"""

from __future__ import annotations

import hashlib
import json
import sys
from uuid import uuid4

import pytest
from app.core.actor import ROLE_ADMIN, Actor
from app.core.db import engine
from app.main import app
from app.models import AppUser, Prototype, Tenant
from app.prototype import html_guard, paths
from app.prototype.core import project_config
from app.services import (
    ai_config_service,
    audit_service,
    closure_review_service,
    prototype_generation_staging,
    prototype_run_service,
    prototype_run_stream,
)
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.common import canonical_hash
from fastapi.testclient import TestClient
from sqlmodel import Session, select


def _default_tenant_id() -> str:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        return tenant.id


def _create_project(client: TestClient, endpoints: list[str] | None = None) -> dict:
    payload: dict = {"code": f"P-LIVE-{uuid4().hex[:6]}", "name": "实时预览测试项目"}
    if endpoints is not None:
        payload["endpoints"] = endpoints
    resp = client.post("/api/v1/projects", json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _create_prototype(client: TestClient, endpoints: list[str] | None = None) -> tuple[dict, dict]:
    project = _create_project(client, endpoints=endpoints)
    req_resp = client.post(
        f"/api/v1/projects/{project['id']}/requirements",
        json={"origin": "greenfield", "name": "实时预览核心功能", "estimate": {"backend": 4}},
    )
    assert req_resp.status_code == 200, req_resp.text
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
    resp = client.post(
        "/api/v1/prototypes",
        json={"project_id": project["id"], "name": "实时预览原型"},
    )
    assert resp.status_code == 200, resp.text
    return project, resp.json()


def _parse_sse_events(body: str) -> list[dict]:
    events: list[dict] = []
    for block in body.split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def test_render_skeleton_page_html_channels_and_html_guard():
    cases = [
        ("A01", "订单台账", "订单管理", "admin", "查看所有订单", "sk-kpi-grid"),
        ("M01", "扫码入库", "仓配作业", "mobile", "司机扫码签收", "sk-icon-grid"),
        ("C01", "冷链驾驶舱", "指挥中心", "screen", "全国温层总览", "sk-screen-grid"),
        ("T01", "自助取件柜", "终端交互", "kiosk", "", "sk-kpi-grid"),
    ]
    for page_id, title, module, channel, desc, expected_marker in cases:
        content = prototype_generation_staging.render_skeleton_page_html(
            page_id, title, module, channel, desc
        )
        assert f'data-page-id="{page_id}"' in content
        assert 'data-proto-skeleton="1"' in content
        assert 'data-region="skeleton-placeholder"' in content
        assert 'class="sk-topbar"' not in content
        assert "正在生成高保真页面…" not in content
        assert title in content
        assert expected_marker in content
        if channel == "screen":
            assert "sk-theme-screen" in content
        html_guard.validate_stored_page_html(content, page_id=page_id)
        processed = html_guard.process_page_html(content, page_id=page_id, title=title)
        assert "skeleton-placeholder" in processed["regions"]

    xss = prototype_generation_staging.render_skeleton_page_html(
        "A02", '<script>alert("x")</script>', "模块<B>", "admin", "说明<img>"
    )
    assert "<script>alert" not in xss
    assert "&lt;script&gt;alert" in xss
    html_guard.validate_stored_page_html(xss, page_id="A02")


def test_seed_staging_placeholders_preserves_locked_and_baseline_routes(tmp_path):
    stage_dir = tmp_path / "stage"
    locked_file = stage_dir / "pages" / "admin" / "a01.html"
    locked_file.parent.mkdir(parents=True, exist_ok=True)
    locked_html = (
        '<!DOCTYPE html><html><body data-page-id="A01">'
        '<main data-region="main">人工精修锁内容</main>'
        '<script src="/static/annotate.js"></script></body></html>'
    )
    locked_file.write_text(locked_html, encoding="utf-8")
    locked_sha = hashlib.sha256(locked_file.read_bytes()).hexdigest()
    (stage_dir / "pages" / "admin" / "a99.html").write_text(
        '<!DOCTYPE html><html><body data-page-id="A99">'
        '<main data-region="main">基线页</main></body></html>',
        encoding="utf-8",
    )

    existing_routes = [
        {
            "id": "A01",
            "title": "锁定首页",
            "path": "./pages/admin/a01.html",
            "channel": "admin",
            "module": "总览",
        },
        {
            "id": "A99",
            "title": "历史基线页",
            "path": "./pages/admin/a99.html",
            "channel": "admin",
            "module": "基线",
        },
    ]
    project_config.write_config_js(stage_dir, "旧名称", "v1.2", existing_routes)

    seeded = prototype_generation_staging.seed_staging_placeholders(
        stage_dir,
        "冷链协同原型",
        ["A01", "A02", "M01", "C01", "T01", "X01"],
        [
            {"id": "A02", "name": "温控告警台账", "module": "告警中心", "description": "冷链告警"},
            {"id": "M01", "title": "司机接单", "module": "移动作业"},
            {"id": "C01", "title": "实时调度大屏", "module": "指挥中心"},
        ],
        {"A01"},
    )

    assert hashlib.sha256(locked_file.read_bytes()).hexdigest() == locked_sha
    assert [item["id"] for item in seeded] == ["A02", "M01", "C01", "T01", "X01"]
    assert [item["channel"] for item in seeded] == ["admin", "mobile", "screen", "kiosk", "admin"]
    assert seeded[0]["title"] == "温控告警台账"
    assert seeded[0]["module"] == "告警中心"
    assert seeded[3] == {"id": "T01", "title": "T01", "module": "T01", "channel": "kiosk"}

    assert (stage_dir / "pages" / "admin" / "a02.html").is_file()
    assert (stage_dir / "pages" / "mobile" / "m01.html").is_file()
    assert (stage_dir / "pages" / "screen" / "c01.html").is_file()
    assert (stage_dir / "pages" / "kiosk" / "t01.html").is_file()
    assert (stage_dir / "pages" / "admin" / "x01.html").is_file()

    cfg = project_config.parse_config_js(stage_dir / "config.js")
    assert cfg["project"] == {"name": "冷链协同原型", "version": "v1.2"}
    route_ids = [r["id"] for r in cfg["routes"]]
    assert route_ids == ["A01", "A99", "A02", "M01", "C01", "T01", "X01"]

    # 未被 AI 覆盖的骨架占位页在提升校验时必须被拦截，防止半成品覆盖正式版
    dummy_proto = Prototype(id="prt_sk", tenant_id="ten_1", project_id="prj_1", name="冷链协同原型")
    stage_ctx = prototype_generation_staging.StagingContext(
        stage_dir=stage_dir,
        locked_hashes={},
        baseline_ids={"A01", "A99"},
    )
    with pytest.raises(prototype_generation_staging.ArtifactValidationError) as exc_info:
        prototype_generation_staging.validate_staging_artifacts(
            dummy_proto,
            stage_ctx,
            ["A02", "M01", "C01", "T01", "X01"],
            [],
            set(),
        )
    assert exc_info.value.code == "PROTOTYPE_PAGE_INCOMPLETE"


def test_consume_structured_line_parses_page_started_and_failed():
    trace = prototype_run_stream.new_trace()

    hit_start, sse_start = prototype_run_stream.consume_structured_line(
        '@@PAGE_STARTED@@{"id":"A01","title":"订单列表"}', "generate", trace
    )
    assert hit_start is True and sse_start is not None
    assert json.loads(sse_start[6:]) == {
        "type": "page_started",
        "mode": "generate",
        "data": {"id": "A01", "title": "订单列表"},
    }

    hit_written, sse_written = prototype_run_stream.consume_structured_line(
        '@@PAGE_WRITTEN@@{"id":"A01","title":"订单列表"}', "generate", trace
    )
    assert hit_written is True and sse_written is not None
    assert trace["pagesWritten"] == ["A01"]
    assert json.loads(sse_written[6:])["type"] == "page_written"

    hit_fail, sse_fail = prototype_run_stream.consume_structured_line(
        '@@PAGE_FAILED@@{"id":"M01","error":"校验失败"}', "generate", trace
    )
    assert hit_fail is True and sse_fail is not None
    assert json.loads(sse_fail[6:]) == {
        "type": "page_failed",
        "mode": "generate",
        "data": {"id": "M01", "error": "校验失败"},
    }


def test_execute_run_seeds_staging_emits_live_events_and_serves_staging_preview(
    client, monkeypatch
):
    _project, proto = _create_prototype(client, endpoints=["客户 H5"])
    monkeypatch.setattr(ai_config_service, "model_available", lambda *_a, **_kw: (True, ""))

    run_resp = client.post(
        f"/api/v1/prototypes/{proto['id']}/runs",
        json={"mode": "generate", "prompt": "生成订单管理与移动端接单页"},
    )
    assert run_resp.status_code == 200, run_resp.text
    run_id = run_resp.json()["id"]

    # 预先写入带标题的 plan.pages 供骨架屏匹配
    with Session(engine) as session:
        run_row = session.get(prototype_run_service.PrototypeRun, run_id)
        assert run_row is not None
        plan_copy = dict(run_row.plan or {})
        plan_copy["pages"] = [
            {"id": "A01", "name": "订单列表", "module": "订单中心", "description": "PC 订单查询"},
            {"id": "M01", "title": "司机接单", "module": "移动作业"},
        ]
        run_row.plan = plan_copy
        session.add(run_row)
        session.commit()

    approve_resp = client.post(
        f"/api/v1/prototypes/{proto['id']}/runs/{run_id}/approve",
        json={"pages": ["A01", "M01"], "endpoints": ["admin", "mobile"]},
    )
    assert approve_resp.status_code == 200, approve_resp.text

    # 子进程脚本：检查 staging 启动时已落盘骨架屏，并回吐逐页状态事件
    child_code = """
import json, os, sys
from pathlib import Path
from app.prototype import paths

proto_dir = paths.prototype_dir(
    os.environ["PROTOTYPE_TENANT_ID"],
    os.environ["PROTOTYPE_PROJECT_ID"],
    os.environ["PROTOTYPE_ID"],
)
stage_dir = proto_dir / ".staging" / os.environ["PROTOTYPE_RUN_ID"]
assert (stage_dir / "config.js").is_file(), "config.js missing"
assert (stage_dir / "pages" / "admin" / "a01.html").is_file(), "a01 skeleton missing"
assert (stage_dir / "pages" / "mobile" / "m01.html").is_file(), "m01 skeleton missing"

def emit(marker, obj):
    print(marker + json.dumps(obj, ensure_ascii=False), flush=True)

emit("@@PAGE_STARTED@@", {"id": "A01", "title": "订单列表"})
emit("@@PAGE_FAILED@@", {"id": "M01", "error": "模拟重试"})
items = [
    ("pages/admin/a01.html", "A01", "订单列表"),
    ("pages/mobile/m01.html", "M01", "司机接单"),
]
for rel, pid, title in items:
    target = stage_dir / rel
    doc = (
        f'<!DOCTYPE html><html><body data-page-id="{pid}">'
        f'<main data-region="main">{title}-高保真</main>'
        '<script src="/static/annotate.js"></script></body></html>'
    )
    target.write_text(doc, encoding="utf-8")
emit("@@PAGE_WRITTEN@@", {"id": "A01", "title": "订单列表"})
emit("@@PAGE_WRITTEN@@", {"id": "M01", "title": "司机接单"})
"""
    monkeypatch.setattr(
        prototype_run_service,
        "build_agent_argv",
        lambda _proto, _run: [sys.executable, "-c", child_code],
    )
    # 关键：将子进程 cwd 指向 apps/api 并保证 PYTHONPATH 可导入 app
    monkeypatch.setattr(paths, "AGENT_CODE_DIR", paths.API_ROOT)

    exec_resp = client.post(f"/api/v1/prototypes/{proto['id']}/runs/{run_id}/execute")
    assert exec_resp.status_code == 200, exec_resp.text
    events = _parse_sse_events(exec_resp.text)
    event_types = [e["type"] for e in events]

    assert "staging_ready" in event_types
    assert event_types.index("staging_ready") < event_types.index("start")
    ready_evt = next(e for e in events if e["type"] == "staging_ready")
    assert ready_evt["runId"] == run_id
    assert [p["id"] for p in ready_evt["pages"]] == ["A01", "M01"]
    assert any(e["type"] == "page_started" and e["data"]["id"] == "A01" for e in events)
    assert any(e["type"] == "page_failed" and e["data"]["id"] == "M01" for e in events)
    assert events[-1]["type"] == "done"
    assert events[-1]["code"] == 0


def test_staging_preview_root_and_fallback_after_promote(client, tmp_path):
    _project, proto = _create_prototype(client)
    tenant_id = _default_tenant_id()
    run_resp = client.post(
        f"/api/v1/prototypes/{proto['id']}/runs",
        json={"mode": "plan", "prompt": "测试 staging 预览"},
    )
    assert run_resp.status_code == 200
    run_id = run_resp.json()["id"]

    # 创建正式版页面与 staging 骨架页面
    base_dir = paths.prototype_dir(tenant_id, proto["projectId"], proto["id"])
    project_config.write_config_js(
        base_dir,
        proto["name"],
        "v1.0",
        [
            {
                "id": "A01",
                "title": "正式页面",
                "path": "./pages/admin/a01.html",
                "channel": "admin",
                "module": "总览",
            }
        ],
    )
    (base_dir / "pages" / "admin").mkdir(parents=True, exist_ok=True)
    (base_dir / "pages" / "admin" / "a01.html").write_text(
        '<!DOCTYPE html><html><body data-page-id="A01">'
        '<main data-region="main">FORMAL_VERSION</main></body></html>',
        encoding="utf-8",
    )

    stage_dir = base_dir / paths.STAGING_DIR_NAME / run_id
    stage_dir.mkdir(parents=True, exist_ok=True)
    prototype_generation_staging.seed_staging_placeholders(
        stage_dir,
        proto["name"],
        ["A01", "M01"],
        [
            {"id": "A01", "title": "草稿骨架", "module": "总览"},
            {"id": "M01", "title": "手机骨架", "module": "移动"},
        ],
        set(),
    )

    assert client.post(f"/api/v1/prototypes/{proto['id']}/preview-session").status_code == 200

    # 带有效 run_id 且 staging 存在时：命中 staging 骨架并透传 runId
    viewer_stage = client.get(f"/prototype-viewer/{proto['id']}?run_id={run_id}")
    assert viewer_stage.status_code == 200
    assert f'"runId": "{run_id}"' in viewer_stage.text
    assert "草稿骨架" in viewer_stage.text

    admin_stage = client.get(f"/prototype-admin/{proto['id']}?run_id={run_id}")
    assert admin_stage.status_code == 200
    assert f'"runId": "{run_id}"' in admin_stage.text

    file_stage = client.get(f"/prototype-files/{proto['id']}/pages/admin/a01.html?run_id={run_id}")
    assert file_stage.status_code == 200
    assert 'data-proto-skeleton="1"' in file_stage.text
    assert 'class="sk-topbar"' not in file_stage.text
    assert "FORMAL_VERSION" not in file_stage.text

    # staging 清理（模拟 promote 结束）或传入非法/不存在 run_id：必须优雅回退正式目录，绝不 404
    for bad_run_id in ("../evil", "prun_nonexistent"):
        fallback_file = client.get(
            f"/prototype-files/{proto['id']}/pages/admin/a01.html?run_id={bad_run_id}"
        )
        assert fallback_file.status_code == 200
        assert "FORMAL_VERSION" in fallback_file.text

    # 清理 staging 后原 run_id 自然回退正式目录
    import shutil

    shutil.rmtree(stage_dir)
    after_promote_file = client.get(
        f"/prototype-files/{proto['id']}/pages/admin/a01.html?run_id={run_id}"
    )
    assert after_promote_file.status_code == 200
    assert "FORMAL_VERSION" in after_promote_file.text
    after_promote_admin = client.get(f"/prototype-admin/{proto['id']}?run_id={run_id}")
    assert after_promote_admin.status_code == 200
    assert '"runId": ""' in after_promote_admin.text


def _extract_mobile_cfg(html_text: str) -> dict:
    marker = "window.__MOBILE_SHELL_CFG__ = "
    idx = html_text.index(marker) + len(marker)
    end = html_text.index(";", idx)
    return json.loads(html_text[idx:end])


@pytest.mark.parametrize(
    ("endpoints", "expected_variant"),
    [
        (["原生 App", "PC Web 管理后台"], "app"),
        (["客户 H5"], "h5"),
        (["原生 App", "微信小程序"], "miniapp"),
        (["微信小程序"], "miniapp"),
        ([], "miniapp"),
    ],
)
def test_prototype_mobile_route_auth_nav_items_and_variant(
    client, monkeypatch, tmp_path, endpoints, expected_variant
):
    shell_dir = tmp_path / "mobile-shell"
    shell_dir.mkdir()
    (shell_dir / "mobile-shell.html").write_text(
        "<!DOCTYPE html><html><head><script>"
        "window.__MOBILE_SHELL_CFG__ = window.__MOBILE_SHELL_CFG__ || { mobileVariant: 'miniapp' };"
        "</script></head><body>Mobile Shell</body></html>",
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "MOBILE_SHELL_DIR", shell_dir)

    _project, proto = _create_prototype(client, endpoints=endpoints)
    tenant_id = _default_tenant_id()
    base_dir = paths.prototype_dir(tenant_id, proto["projectId"], proto["id"])
    project_config.write_config_js(
        base_dir,
        proto["name"],
        "v1.0",
        [
            {
                "id": "A01",
                "title": "后台总览",
                "path": "./pages/admin/a01.html",
                "channel": "admin",
                "module": "后台",
            },
            {
                "id": "M00",
                "title": "登录页",
                "path": "./pages/mobile/m00.html",
                "channel": "mobile",
                "module": "认证",
                "navHidden": True,
            },
            {
                "id": "M01",
                "title": "移动首页",
                "path": "./pages/mobile/m01.html",
                "channel": "mobile",
                "module": "首页",
            },
            {
                "id": "C01",
                "title": "大屏",
                "path": "./pages/screen/c01.html",
                "channel": "screen",
                "module": "指挥",
            },
        ],
    )

    # 未开预览会话 -> 401 fallback
    unauth = client.get(f"/prototype-mobile/{proto['id']}")
    assert unauth.status_code == 401

    assert client.post(f"/api/v1/prototypes/{proto['id']}/preview-session").status_code == 200

    # 原型 id 不匹配 -> 404 fallback
    mismatch = client.get("/prototype-mobile/prt_other")
    assert mismatch.status_code == 404

    resp = client.get(f"/prototype-mobile/{proto['id']}?annotate=1")
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store"

    cfg = _extract_mobile_cfg(resp.text)
    assert cfg["pid"] == proto["id"]
    assert cfg["filesBase"] == f"/prototype-files/{proto['id']}/"
    assert cfg["mobileVariant"] == expected_variant
    assert cfg["annotate"] is True
    assert cfg["initialPage"] == "M01"
    assert cfg["runId"] == ""
    assert [item["id"] for item in cfg["navItems"]] == ["M00", "M01"]
    assert cfg["navItems"][0]["navHidden"] is True
    assert cfg["navItems"][1]["file"] == "mobile/m01.html"

    # 跨租户不可访问 -> preview-session 返回 404
    with Session(engine) as session:
        other_tenant = Tenant(code=f"ten-other-{uuid4().hex[:6]}", name="其他租户")
        session.add(other_tenant)
        session.flush()
        from app.core.security import hash_password

        session.add(
            AppUser(
                tenant_id=other_tenant.id,
                email=f"u-{other_tenant.code}@example.com",
                display_name="Other",
                hashed_password=hash_password("pass123"),
                role="admin",
            )
        )
        session.commit()
        other_login_code = other_tenant.code

    with TestClient(app) as other_client:
        login_resp = other_client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": other_login_code,
                "email": f"u-{other_login_code}@example.com",
                "password": "pass123",
            },
        )
        assert login_resp.status_code == 200
        other_client.headers.update(
            {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
        )
        assert (
            other_client.post(f"/api/v1/prototypes/{proto['id']}/preview-session").status_code
            == 404
        )


def test_prototype_mobile_staging_run_id_and_head_fallback_injection(client, monkeypatch, tmp_path):
    shell_dir = tmp_path / "mobile-shell-minimal"
    shell_dir.mkdir()
    (shell_dir / "mobile-shell.html").write_text(
        "<!DOCTYPE html><html><head><title>Mobile</title></head><body>Shell</body></html>",
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "MOBILE_SHELL_DIR", shell_dir)

    _project, proto = _create_prototype(client, endpoints=["客户 H5"])
    tenant_id = _default_tenant_id()
    run_resp = client.post(
        f"/api/v1/prototypes/{proto['id']}/runs",
        json={"mode": "plan", "prompt": "移动端 staging 测试"},
    )
    assert run_resp.status_code == 200
    run_id = run_resp.json()["id"]

    base_dir = paths.prototype_dir(tenant_id, proto["projectId"], proto["id"])
    stage_dir = base_dir / paths.STAGING_DIR_NAME / run_id
    stage_dir.mkdir(parents=True, exist_ok=True)
    prototype_generation_staging.seed_staging_placeholders(
        stage_dir,
        proto["name"],
        ["M02"],
        [{"id": "M02", "title": "我的报货", "module": "门店"}],
        set(),
    )

    assert client.post(f"/api/v1/prototypes/{proto['id']}/preview-session").status_code == 200
    resp = client.get(f"/prototype-mobile/{proto['id']}?run_id={run_id}")
    assert resp.status_code == 200
    cfg = _extract_mobile_cfg(resp.text)
    assert cfg["runId"] == run_id
    assert cfg["mobileVariant"] == "h5"
    assert [item["id"] for item in cfg["navItems"]] == ["M02"]


def test_html_guard_lucide_auto_inject_and_picsum_whitelist():
    raw = (
        '<main data-region="card-list">'
        '<i data-lucide="shopping-bag"></i>'
        '<img src="https://picsum.photos/seed/sku-earbuds/300/300" alt="耳机">'
        '<img src="https://fastly.picsum.photos/seed/cover/200/200" alt="封面">'
        "</main>"
    )
    processed = html_guard.process_page_html(raw, page_id="M01", title="商品")
    assert "/static/vendor/lucide.min.js" in processed["html"]
    assert "https://picsum.photos/seed/sku-earbuds/300/300" in processed["html"]
    html_guard.validate_stored_page_html(processed["html"], page_id="M01")

    # 其他外部图床与脚本外链仍必须严格拦截
    with pytest.raises(html_guard.HtmlValidationError) as bad_img:
        html_guard.process_page_html(
            '<main data-region="m"><img src="https://evil.example.com/a.png"></main>',
            page_id="M02",
        )
    assert bad_img.value.code == "HTML_EXTERNAL_URL"

    with pytest.raises(html_guard.HtmlValidationError) as bad_script:
        html_guard.process_page_html(
            '<main data-region="m"><script src="https://picsum.photos/evil.js"></script></main>',
            page_id="M03",
        )
    assert bad_script.value.code == "HTML_EXTERNAL_URL"


def test_mobile_nav_items_infer_semantic_lucide_icons():
    from app.prototype import preview_helpers

    cfg = {
        "routes": [
            {
                "id": "M01",
                "title": "退款进度",
                "path": "./pages/mobile/m01.html",
                "channel": "mobile",
            },
            {
                "id": "M02",
                "title": "我的订单",
                "path": "./pages/mobile/m02.html",
                "channel": "mobile",
            },
            {
                "id": "M03",
                "title": "下单与支付",
                "path": "./pages/mobile/m03.html",
                "channel": "mobile",
            },
            {
                "id": "M04",
                "title": "商品与购物车",
                "path": "./pages/mobile/m04.html",
                "channel": "mobile",
            },
            {
                "id": "M05",
                "title": "自定义页",
                "path": "./pages/mobile/m05.html",
                "channel": "mobile",
                "icon": "sparkles",
            },
        ]
    }
    items = preview_helpers.build_mobile_nav_items(cfg)
    assert [it["icon"] for it in items] == [
        "rotate-ccw",
        "clipboard-list",
        "credit-card",
        "shopping-bag",
        "sparkles",
    ]
