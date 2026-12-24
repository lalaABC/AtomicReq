from datetime import datetime
from typing import Any

from sqlalchemy import Column, Text, UniqueConstraint
from sqlmodel import Field

from app.models.base import TenantScoped, json_col, new_id, utcnow


class DocumentTemplate(TenantScoped, table=True):
    __tablename__: Any = "document_template"
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="uq_document_template_tenant_key"),)

    id: str = Field(default_factory=lambda: new_id("tpl"), primary_key=True)
    key: str = Field(index=True)
    name: str
    kind: str = Field(default="requirement_spec", index=True)
    version: str = Field(default="1.0.0")
    sections: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    created_at: datetime = Field(default_factory=utcnow)


class DocumentManifest(TenantScoped, table=True):
    """Composition recipe: section -> pinned refs. Documents are projections, not sources."""

    __tablename__: Any = "document_manifest"
    __table_args__ = ()

    id: str = Field(default_factory=lambda: new_id("mnf"), primary_key=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    template_id: str = Field(foreign_key="document_template.id", index=True)
    baseline_id: str | None = Field(default=None, foreign_key="baseline.id", index=True)
    refs: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    status: str = Field(default="draft", index=True)
    created_at: datetime = Field(default_factory=utcnow)


class DocumentVersion(TenantScoped, table=True):
    __tablename__: Any = "document_version"
    __table_args__ = (
        UniqueConstraint("manifest_id", "content_version", name="uq_document_version_content"),
    )

    id: str = Field(default_factory=lambda: new_id("dov"), primary_key=True)
    manifest_id: str = Field(foreign_key="document_manifest.id", index=True)
    content_version: str = Field(index=True)
    rendered: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    markdown: str | None = Field(default=None, sa_column=Column(Text))
    content_hash: str = Field(index=True)
    status: str = Field(default="draft", index=True)
    approved_by: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


class ExportJob(TenantScoped, table=True):
    __tablename__: Any = "export_job"
    __table_args__ = ()

    id: str = Field(default_factory=lambda: new_id("exp"), primary_key=True)
    document_version_id: str = Field(foreign_key="document_version.id", index=True)
    format: str = Field(index=True)  # docx/xlsx/md/pdf/xmind
    purpose: str = Field(default="delivery", index=True)
    status: str = Field(default="queued", index=True)
    file_path: str | None = Field(default=None, sa_column=Column(Text))
    error: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None
