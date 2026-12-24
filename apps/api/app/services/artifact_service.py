"""项目产物目录：按类别只读聚合本项目在库与落盘的产物。

每个查询都显式带 tenant_id，入口统一走 require_project_access（RLS 默认关闭，
不能指望数据库兜底）。不新增表和字段。
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import (
    AgentAssemblyRun,
    Baseline,
    DocumentManifest,
    DocumentTemplate,
    DocumentVersion,
    ExportJob,
    Project,
    ProjectFlow,
    ProjectRequirement,
    ProjectReview,
    Prototype,
    PrototypeRun,
    SourceDocument,
    TestCase,
)
from app.services import export_service, project_memory_catalog, project_service

# shortcut: 单类别不设条数上限，当前项目产物量级小；出现万级条目再加 limit + total


def list_artifacts(session: Session, actor: Actor, project_id: str) -> dict[str, Any]:
    project = project_service.require_project_access(session, project_id, actor)
    tenant_id = actor.tenant_id
    categories = [
        _category("prototypes", "页面原型", _prototypes(session, tenant_id, project)),
        _category("exports", "导出包", _exports(session, actor, project)),
        _category("documents", "需求方案文档", _documents(session, tenant_id, project)),
        _category(
            "memory",
            "项目记忆",
            project_memory_catalog.list_memories(session, actor, project.id)["items"],
        ),
        _category("requirements", "项目需求项", _requirements(session, tenant_id, project)),
        _category("flows", "业务流程", _flows(session, tenant_id, project)),
        _category("reviews", "定稿锁版与工时评审", _reviews(session, tenant_id, project)),
        _category("baselines", "定稿锁版快照", _baselines(session, tenant_id, project)),
        _category("testcases", "测试用例", _testcases(session, tenant_id, project)),
        _category("sources", "原始资料", _sources(session, tenant_id, project)),
        _category("runs", "运行记录", _runs(session, tenant_id, project)),
    ]
    return {"project_id": project.id, "categories": categories}


def _category(key: str, label: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"key": key, "label": label, "count": len(items), "items": items}


def _prototypes(session: Session, tenant_id: str, project: Project) -> list[dict[str, Any]]:
    rows = session.exec(
        select(Prototype)
        .where(col(Prototype.tenant_id) == tenant_id, col(Prototype.project_id) == project.id)
        .order_by(col(Prototype.updated_at).desc())
    ).all()
    return [
        {
            "id": row.id,
            "name": row.name,
            "status": row.status,
            "page_count": row.page_count,
            "updated_at": row.updated_at,
        }
        for row in rows
    ]


def _exports(session: Session, actor: Actor, project: Project) -> list[dict[str, Any]]:
    tenant_id = actor.tenant_id
    rows = session.exec(
        select(ExportJob)
        .join(DocumentVersion, col(ExportJob.document_version_id) == col(DocumentVersion.id))
        .join(DocumentManifest, col(DocumentVersion.manifest_id) == col(DocumentManifest.id))
        .where(
            col(ExportJob.tenant_id) == tenant_id,
            col(DocumentVersion.tenant_id) == tenant_id,
            col(DocumentManifest.tenant_id) == tenant_id,
            col(DocumentManifest.project_id) == project.id,
        )
        .order_by(col(ExportJob.created_at).desc())
    ).all()
    return [export_service.export_summary(row) for row in rows]


def _documents(session: Session, tenant_id: str, project: Project) -> list[dict[str, Any]]:
    rows = session.exec(
        select(DocumentVersion, DocumentTemplate)
        .join(DocumentManifest, col(DocumentVersion.manifest_id) == col(DocumentManifest.id))
        .join(DocumentTemplate, col(DocumentManifest.template_id) == col(DocumentTemplate.id))
        .where(
            col(DocumentVersion.tenant_id) == tenant_id,
            col(DocumentManifest.tenant_id) == tenant_id,
            col(DocumentManifest.project_id) == project.id,
        )
        .order_by(col(DocumentVersion.created_at).desc())
    ).all()
    return [
        {
            "id": version.id,
            "content_version": version.content_version,
            "status": version.status,
            "template": template.name,
            "created_at": version.created_at,
        }
        for version, template in rows
    ]


def _requirements(session: Session, tenant_id: str, project: Project) -> list[dict[str, Any]]:
    rows = session.exec(
        select(ProjectRequirement)
        .where(
            col(ProjectRequirement.tenant_id) == tenant_id,
            col(ProjectRequirement.project_id) == project.id,
        )
        .order_by(col(ProjectRequirement.created_at).desc())
    ).all()
    return [
        {
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "origin": row.origin,
            "status": row.status,
            "priority": row.priority,
            "updated_at": row.updated_at,
        }
        for row in rows
    ]


def _flows(session: Session, tenant_id: str, project: Project) -> list[dict[str, Any]]:
    rows = session.exec(
        select(ProjectFlow)
        .where(
            col(ProjectFlow.tenant_id) == tenant_id,
            col(ProjectFlow.project_id) == project.id,
        )
        .order_by(col(ProjectFlow.updated_at).desc())
    ).all()
    return [
        {
            "id": row.id,
            "title": row.title,
            "source": row.source,
            "status": row.status,
            "updated_at": row.updated_at,
        }
        for row in rows
    ]


def _reviews(session: Session, tenant_id: str, project: Project) -> list[dict[str, Any]]:
    rows = session.exec(
        select(ProjectReview)
        .where(
            col(ProjectReview.tenant_id) == tenant_id,
            col(ProjectReview.project_id) == project.id,
        )
        .order_by(col(ProjectReview.created_at).desc())
    ).all()
    return [
        {"id": row.id, "version": row.version, "status": row.status, "created_at": row.created_at}
        for row in rows
    ]


def _baselines(session: Session, tenant_id: str, project: Project) -> list[dict[str, Any]]:
    rows = session.exec(
        select(Baseline)
        .where(col(Baseline.tenant_id) == tenant_id, col(Baseline.project_id) == project.id)
        .order_by(col(Baseline.created_at).desc())
    ).all()
    return [
        {"id": row.id, "kind": row.kind, "version": row.version, "created_at": row.created_at}
        for row in rows
    ]


def _testcases(session: Session, tenant_id: str, project: Project) -> list[dict[str, Any]]:
    rows = session.exec(
        select(TestCase)
        .where(col(TestCase.tenant_id) == tenant_id, col(TestCase.project_id) == project.id)
        .order_by(col(TestCase.created_at).desc())
    ).all()
    return [
        {
            "id": row.id,
            "code": row.code,
            "title": row.title,
            "category": row.category,
            "priority": row.priority,
            "review_status": row.review_status,
        }
        for row in rows
    ]


def _sources(session: Session, tenant_id: str, project: Project) -> list[dict[str, Any]]:
    rows = session.exec(
        select(SourceDocument)
        .where(
            col(SourceDocument.tenant_id) == tenant_id,
            col(SourceDocument.project_id) == project.id,
        )
        .order_by(col(SourceDocument.created_at).desc())
    ).all()
    return [
        {
            "id": row.id,
            "path": row.path,
            "doc_type": row.doc_type,
            "mime": row.mime,
            "size_bytes": row.size_bytes,
            "created_at": row.created_at,
        }
        for row in rows
    ]


def _runs(session: Session, tenant_id: str, project: Project) -> list[dict[str, Any]]:
    prototype_runs = session.exec(
        select(PrototypeRun)
        .join(Prototype, col(PrototypeRun.prototype_id) == col(Prototype.id))
        .where(
            col(PrototypeRun.tenant_id) == tenant_id,
            col(Prototype.tenant_id) == tenant_id,
            col(Prototype.project_id) == project.id,
        )
        .order_by(col(PrototypeRun.created_at).desc())
    ).all()
    assembly_runs = session.exec(
        select(AgentAssemblyRun)
        .where(
            col(AgentAssemblyRun.tenant_id) == tenant_id,
            col(AgentAssemblyRun.project_id) == project.id,
        )
        .order_by(col(AgentAssemblyRun.created_at).desc())
    ).all()
    items = [
        {
            "id": row.id,
            "kind": "prototype",
            "prototype_id": row.prototype_id,
            "mode": row.mode,
            "status": row.status,
            "created_at": row.created_at,
        }
        for row in prototype_runs
    ] + [
        {
            "id": row.id,
            "kind": "assembly",
            "status": row.status,
            "created_at": row.created_at,
        }
        for row in assembly_runs
    ]
    return sorted(items, key=lambda item: item["created_at"], reverse=True)
