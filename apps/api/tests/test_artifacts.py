"""项目产物目录接口：聚合与访问门禁。"""

import pytest
from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import (
    AppUser,
    DocumentManifest,
    DocumentTemplate,
    DocumentVersion,
    ExportJob,
    Project,
    Prototype,
    SourceBlob,
    SourceDocument,
    Tenant,
    TestCase,
)
from app.prototype import paths
from fastapi.testclient import TestClient
from sqlmodel import Session, select


def _seed_project() -> Project:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        project = Project(
            tenant_id=tenant.id,
            code="P-ART",
            name="产物目录项目",
            stage="scoping",
            owner_id=None,
        )
        session.add(project)
        session.flush()
        template = DocumentTemplate(
            tenant_id=tenant.id,
            key="req_spec",
            name="需求规格书",
            kind="requirement_spec",
        )
        session.add(template)
        session.flush()
        manifest = DocumentManifest(
            tenant_id=tenant.id, project_id=project.id, template_id=template.id
        )
        session.add(manifest)
        session.flush()
        version = DocumentVersion(
            tenant_id=tenant.id,
            manifest_id=manifest.id,
            content_version="v1",
            content_hash="h" * 64,
            status="published",
        )
        session.add(version)
        session.flush()
        session.add(
            ExportJob(
                tenant_id=tenant.id,
                document_version_id=version.id,
                format="docx",
                status="completed",
                file_path="tenants/x/projects/y/exports/缺失.docx",
            )
        )
        session.add(
            Prototype(
                tenant_id=tenant.id,
                project_id=project.id,
                name="收银台原型",
                status="ready",
                page_count=3,
            )
        )
        session.add(
            TestCase(
                tenant_id=tenant.id,
                project_id=project.id,
                code="TC-ART-1",
                title="下单成功",
            )
        )
        blob = SourceBlob(
            tenant_id=tenant.id,
            sha256="a" * 64,
            size_bytes=10,
            first_seen_path="原始需求/收款.xlsx",
        )
        session.add(blob)
        session.flush()
        session.add(
            SourceDocument(
                tenant_id=tenant.id,
                project_id=project.id,
                blob_id=blob.id,
                path="原始需求/收款.xlsx",
                sha256="a" * 64,
                size_bytes=10,
                doc_type="xlsx",
            )
        )
        session.commit()
        session.refresh(project)
        return project


def _bd_client() -> TestClient:
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        session.add(
            AppUser(
                tenant_id=tenant.id,
                email="bd-artifacts@example.com",
                display_name="BD",
                hashed_password=hash_password("bd123"),
                role="bd",
            )
        )
        session.commit()
    client = TestClient(app)
    token = (
        client.post(
            "/api/v1/auth/login",
            json={
                "tenant_code": "default",
                "email": "bd-artifacts@example.com",
                "password": "bd123",
            },
        )
        .raise_for_status()
        .json()["access_token"]
    )
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


def test_artifacts_aggregates_by_category(client):
    project = _seed_project()
    response = client.get(f"/api/v1/projects/{project.id}/artifacts")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["project_id"] == project.id
    by_key = {category["key"]: category for category in body["categories"]}
    assert by_key["prototypes"]["count"] == 1
    assert by_key["prototypes"]["items"][0]["name"] == "收银台原型"
    assert by_key["exports"]["count"] == 1
    export = by_key["exports"]["items"][0]
    assert export["available"] is False
    assert export["download_url"].endswith(f"/exports/{export['id']}/download")
    assert by_key["testcases"]["count"] == 1
    assert by_key["sources"]["items"][0]["path"] == "原始需求/收款.xlsx"
    # 每个类别都带 count，与 items 长度一致
    assert all(category["count"] == len(category["items"]) for category in body["categories"])


def test_artifacts_hidden_from_users_without_project_access(client):
    project = _seed_project()
    bd = _bd_client()
    response = bd.get(f"/api/v1/projects/{project.id}/artifacts")
    assert response.status_code == 404, response.text


def _seed_export(
    *, code: str = "P-EXPORT", absolute_path: str | None = None
) -> tuple[Project, str, str]:
    """建项目 + 文档版本 + 1 个导出任务，返回 (项目, 版本 id, 任务 id)。"""
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        project = Project(tenant_id=tenant.id, code=code, name="导出项目", stage="scoping")
        session.add(project)
        session.flush()
        template = DocumentTemplate(
            tenant_id=tenant.id, key="req_spec", name="需求规格书", kind="requirement_spec"
        )
        session.add(template)
        session.flush()
        manifest = DocumentManifest(
            tenant_id=tenant.id, project_id=project.id, template_id=template.id
        )
        session.add(manifest)
        session.flush()
        version = DocumentVersion(
            tenant_id=tenant.id,
            manifest_id=manifest.id,
            content_version="1.0.0",
            content_hash="h" * 64,
            markdown="# 标题\n",
        )
        session.add(version)
        session.flush()
        job = ExportJob(
            tenant_id=tenant.id,
            document_version_id=version.id,
            format="docx",
            status="completed",
            file_path=absolute_path,
        )
        session.add(job)
        session.commit()
        session.refresh(project)
        return project, version.id, job.id


def _seed_exported_file() -> tuple[Project, str, str]:
    project, version_id, job_id = _seed_export(code="P-FILE")
    with Session(engine) as session:
        job = session.get(ExportJob, job_id)
        assert job is not None
        target = paths.exports_dir(job.tenant_id, project.id) / "包.docx"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"docx bytes")
        job.file_path = paths.data_relative(target)
        session.add(job)
        session.commit()
    return project, version_id, job_id


def _other_tenant_client() -> TestClient:
    with Session(engine) as session:
        tenant = Tenant(code="other-export", name="外部租户", status="active")
        session.add(tenant)
        session.flush()
        session.add(
            AppUser(
                tenant_id=tenant.id,
                email="outsider-export@example.com",
                display_name="外部管理员",
                hashed_password=hash_password("outsider123"),
                role="admin",
            )
        )
        session.commit()
    client = TestClient(app)
    response = client.post(
        "/api/v1/auth/login",
        json={
            "tenant_code": "other-export",
            "email": "outsider-export@example.com",
            "password": "outsider123",
        },
    )
    assert response.status_code == 200, response.text
    client.headers.update({"Authorization": f"Bearer {response.json()['access_token']}"})
    return client


def test_export_summary_never_returns_absolute_paths(client):
    project, version_id, job_id = _seed_export(code="P-ABS", absolute_path="/srv/secret/导出.docx")
    listed = client.get(f"/api/v1/documents/{version_id}/exports")
    assert listed.status_code == 200, listed.text
    row = next(item for item in listed.json() if item["id"] == job_id)
    assert row["file_path"] is None
    assert row["available"] is False

    artifacts = client.get(f"/api/v1/projects/{project.id}/artifacts").json()
    exports = next(c for c in artifacts["categories"] if c["key"] == "exports")
    assert exports["items"][0]["file_path"] is None


def test_export_failure_hides_server_paths_from_api(client, monkeypatch):
    project, version_id, _ = _seed_export(code="P-FAIL")
    from app.services import doc_service_export

    secret_path = paths.DATA_ROOT / "tenants" / "t" / "projects" / "p" / "exports" / "失败.docx"

    def fail_write(_rendered, _target):
        raise PermissionError(f"[Errno 13] Permission denied: '{secret_path}'")

    monkeypatch.setattr(doc_service_export, "write_docx", fail_write)
    with pytest.raises(PermissionError):
        client.post(f"/api/v1/documents/{version_id}/export", json={"format": "docx"})

    listed = client.get(f"/api/v1/documents/{version_id}/exports")
    assert listed.status_code == 200
    failed = next(row for row in listed.json() if row["status"] == "failed")
    assert failed["error"] == "导出失败，详见服务端日志"
    assert str(paths.DATA_ROOT) not in listed.text

    artifacts = client.get(f"/api/v1/projects/{project.id}/artifacts")
    assert str(paths.DATA_ROOT) not in artifacts.text
    exports = next(c for c in artifacts.json()["categories"] if c["key"] == "exports")
    assert exports["items"][0]["error"] == "导出失败，详见服务端日志"

    # 原始异常（含绝对路径）只留在服务端库记录里供排查。
    with Session(engine) as session:
        job = session.exec(select(ExportJob).where(ExportJob.status == "failed")).one()
        assert str(paths.DATA_ROOT) in (job.error or "")


def test_export_filename_sanitizes_project_code(client):
    _, version_id, _ = _seed_export(code="../../逃逸")
    response = client.post(f"/api/v1/documents/{version_id}/export", json={"format": "md"})
    assert response.status_code == 200, response.text
    relative = response.json()["file_path"]
    assert relative is not None
    assert ".." not in relative
    target = paths.resolve_data_path(relative)
    assert target.is_file()
    assert target.is_relative_to(paths.DATA_ROOT)
    assert not (paths.DATA_ROOT.parent / "逃逸").exists()


def test_export_download_checks_project_access_and_tenant(client):
    _, _, job_id = _seed_exported_file()
    url = f"/api/v1/documents/exports/{job_id}/download"

    allowed = client.get(url)
    assert allowed.status_code == 200, allowed.text
    assert allowed.content == b"docx bytes"

    bd = _bd_client()
    assert bd.get(url).status_code == 404
    assert _other_tenant_client().get(url).status_code == 404
