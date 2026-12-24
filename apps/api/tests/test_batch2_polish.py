"""Batch 2 polish contract tests: prototype ZIP download, project members, and archive/restore."""

from __future__ import annotations

import io
import zipfile

from app.core.db import engine
from app.core.security import hash_password
from app.models import AppUser, Prototype, Tenant
from app.prototype import paths
from sqlmodel import Session, select


def test_prototype_download_zip_packs_safe_artifacts_only(client):
    project_resp = client.post(
        "/api/v1/projects",
        json={"code": "PRJ-ZIP-001", "name": "原型打包测试项目"},
    )
    assert project_resp.status_code == 200, project_resp.text
    project_id = project_resp.json()["id"]

    proto_resp = client.post(
        "/api/v1/prototypes",
        json={"project_id": project_id, "name": "离线演示原型"},
    )
    assert proto_resp.status_code == 200, proto_resp.text
    prototype_id = proto_resp.json()["id"]

    # Missing directory returns 404
    missing_resp = client.get(f"/api/v1/prototypes/{prototype_id}/download-zip")
    assert missing_resp.status_code == 404

    with Session(engine) as session:
        proto = session.get(Prototype, prototype_id)
        assert proto is not None
        tenant_id = proto.tenant_id

    proto_dir = paths.prototype_dir(tenant_id, project_id, prototype_id)
    (proto_dir / "pages").mkdir(parents=True, exist_ok=True)
    (proto_dir / ".staging").mkdir(parents=True, exist_ok=True)
    (proto_dir / "config.js").write_text(
        "window.prototypeConfig = "
        '{"project":{"name":"离线演示原型"},'
        '"routes":[{"id":"A01","title":"首页","channel":"admin","path":"./pages/home.html"}]};',
        encoding="utf-8",
    )
    (proto_dir / "pages" / "home.html").write_text(
        '<main data-region="main"><h1>Home</h1></main>', encoding="utf-8"
    )
    # 隐藏目录、敏感文件与脚本文件绝不能进入离线分发包
    (proto_dir / ".staging" / "draft.html").write_text("<h1>Hidden</h1>", encoding="utf-8")
    (proto_dir / ".env").write_text("SECRET=1", encoding="utf-8")
    (proto_dir / "dump.py").write_text("print('skip')", encoding="utf-8")

    resp = client.get(f"/api/v1/prototypes/{prototype_id}/download-zip")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("application/zip")
    assert resp.content[:2] == b"PK"

    with zipfile.ZipFile(io.BytesIO(resp.content), "r") as zf:
        names = set(zf.namelist())
        assert any(n.endswith("/index.html") for n in names)
        assert any(n.endswith("/pages/home.html") for n in names)
        assert not any(".staging" in n for n in names)
        assert not any(n.endswith(".env") for n in names)
        assert not any(n.endswith("dump.py") for n in names)


def test_project_members_lifecycle_and_archive_restore(client):
    project_resp = client.post(
        "/api/v1/projects",
        json={"code": "PRJ-MEM-001", "name": "成员与归档测试项目"},
    )
    assert project_resp.status_code == 200, project_resp.text
    project_id = project_resp.json()["id"]

    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert tenant is not None
        member_user = AppUser(
            tenant_id=tenant.id,
            email="member@test.local",
            display_name="售前成员甲",
            hashed_password=hash_password("pass123"),
            role="bd",
            department="华东售前",
        )
        session.add(member_user)
        session.commit()
        session.refresh(member_user)
        member_user_id = member_user.id

    # Initial members list contains candidate but no explicit member
    initial_resp = client.get(f"/api/v1/projects/{project_id}/members")
    assert initial_resp.status_code == 200, initial_resp.text
    initial_data = initial_resp.json()
    assert initial_data["items"] == []
    assert any(c["id"] == member_user_id for c in initial_data["candidates"])

    # Add member
    add_resp = client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"user_id": member_user_id},
    )
    assert add_resp.status_code == 200, add_resp.text
    added = add_resp.json()
    assert added["user_id"] == member_user_id
    assert added["display_name"] == "售前成员甲"

    # Duplicate add returns 409
    dup_resp = client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"user_id": member_user_id},
    )
    assert dup_resp.status_code == 409

    # List reflects added member and excludes them from candidates
    after_add = client.get(f"/api/v1/projects/{project_id}/members").json()
    assert len(after_add["items"]) == 1
    assert after_add["items"][0]["user_id"] == member_user_id
    assert all(c["id"] != member_user_id for c in after_add["candidates"])

    # Remove member
    del_resp = client.delete(f"/api/v1/projects/{project_id}/members/{member_user_id}")
    assert del_resp.status_code == 200, del_resp.text
    assert del_resp.json()["deleted"] is True

    after_del = client.get(f"/api/v1/projects/{project_id}/members").json()
    assert after_del["items"] == []

    # Archive project via PATCH
    archive_resp = client.patch(
        f"/api/v1/projects/{project_id}",
        json={"stage": "archived", "status": "archived"},
    )
    assert archive_resp.status_code == 200, archive_resp.text
    assert archive_resp.json()["stage"] == "archived"
    assert archive_resp.json()["status"] == "archived"

    # Excluded from default active list, included when stage=archived
    active_list = client.get("/api/v1/projects").json()["items"]
    assert all(item["id"] != project_id for item in active_list)
    archived_list = client.get(
        "/api/v1/projects", params={"stage": "archived", "include_archived": "true"}
    ).json()["items"]
    assert any(item["id"] == project_id for item in archived_list)

    # Restore project
    restore_resp = client.patch(
        f"/api/v1/projects/{project_id}",
        json={"stage": "scoping", "status": "active"},
    )
    assert restore_resp.status_code == 200, restore_resp.text
    assert restore_resp.json()["stage"] == "scoping"
    assert restore_resp.json()["status"] == "active"
