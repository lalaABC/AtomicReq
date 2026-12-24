from datetime import datetime
from typing import Any

from sqlalchemy import Column, Index, Text, UniqueConstraint, text
from sqlmodel import Field, SQLModel

from app.models.base import TenantScoped, json_col, new_id, utcnow

# 正式 6 态项目生命周期枚举（G9）
PROJECT_STAGE_LEAD = "lead"
PROJECT_STAGE_SCOPING = "scoping"
PROJECT_STAGE_PROTOTYPING = "prototyping"
PROJECT_STAGE_REVIEW = "review"
PROJECT_STAGE_APPROVED = "approved"
PROJECT_STAGE_ARCHIVED = "archived"

PROJECT_STAGES: tuple[str, ...] = (
    PROJECT_STAGE_LEAD,
    PROJECT_STAGE_SCOPING,
    PROJECT_STAGE_PROTOTYPING,
    PROJECT_STAGE_REVIEW,
    PROJECT_STAGE_APPROVED,
    PROJECT_STAGE_ARCHIVED,
)

PROJECT_STAGE_LABELS: dict[str, str] = {
    PROJECT_STAGE_LEAD: "需求沟通",
    PROJECT_STAGE_SCOPING: "方案确认",
    PROJECT_STAGE_PROTOTYPING: "原型预览",
    PROJECT_STAGE_REVIEW: "待工时评审",
    PROJECT_STAGE_APPROVED: "已批准锁版",
    PROJECT_STAGE_ARCHIVED: "已归档",
}

# 向后兼容历史阶段值（读取与校验层兼容，不破坏既有数据与旧测试）
LEGACY_PROJECT_STAGE_MAP: dict[str, str] = {
    "quoted": PROJECT_STAGE_REVIEW,
    "archive": PROJECT_STAGE_ARCHIVED,
    "discovery": PROJECT_STAGE_LEAD,
    "pending_review": PROJECT_STAGE_REVIEW,
    "revising": PROJECT_STAGE_SCOPING,
}
ARCHIVED_PROJECT_STAGES: frozenset[str] = frozenset({PROJECT_STAGE_ARCHIVED, "archive"})
ALLOWED_PROJECT_STAGES: frozenset[str] = frozenset(PROJECT_STAGES) | frozenset(
    LEGACY_PROJECT_STAGE_MAP.keys()
)


class Customer(TenantScoped, table=True):
    __tablename__: Any = "customer"
    __table_args__ = (Index("ix_customer_tenant_name", "tenant_id", "name"),)

    id: str = Field(default_factory=lambda: new_id("cus"), primary_key=True)
    name: str = Field(index=True)
    aliases: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    industry: str | None = Field(default=None, index=True)
    note: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)


class Project(TenantScoped, table=True):
    """A deal / opportunity, not a delivery project."""

    __tablename__: Any = "project"
    __table_args__ = (
        Index("ix_project_customer_stage", "customer_id", "stage"),
        UniqueConstraint("tenant_id", "code", name="uq_project_tenant_code"),
    )

    id: str = Field(default_factory=lambda: new_id("prj"), primary_key=True)
    code: str = Field(index=True)
    name: str = Field(index=True)
    customer_id: str | None = Field(default=None, foreign_key="customer.id", index=True)
    industry: str | None = Field(default=None, index=True)
    endpoints: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    tech_stack: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    region: str | None = None
    stage: str = Field(default="lead", index=True)
    draft_base_version: int | None = None
    initial_brief: str | None = Field(default=None, sa_column=Column(Text))
    department: str | None = Field(default=None, index=True)
    created_by: str | None = Field(default=None, index=True)
    owner_id: str | None = Field(default=None, index=True)
    business_date: datetime | None = Field(default=None, index=True)
    source_dir: str | None = Field(default=None, sa_column=Column(Text))
    status: str = Field(default="active", index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class SourceBlob(TenantScoped, table=True):
    """Content-addressed original file. One row per (tenant, sha256)."""

    __tablename__: Any = "source_blob"
    __table_args__ = (UniqueConstraint("tenant_id", "sha256", name="uq_source_blob_tenant_sha256"),)

    id: str = Field(default_factory=lambda: new_id("blb"), primary_key=True)
    sha256: str = Field(index=True)
    size_bytes: int = Field(default=0)
    mime: str | None = None
    first_seen_path: str = Field(sa_column=Column(Text, nullable=False))
    created_at: datetime = Field(default_factory=utcnow)


class SourceDocument(TenantScoped, table=True):
    """Immutable original file reference. The file itself lives on disk / object storage."""

    __tablename__: Any = "source_document"
    __table_args__ = (
        Index("ix_source_document_project_type", "project_id", "doc_type"),
        Index(
            "uq_source_document_project_blob",
            "tenant_id",
            "project_id",
            "blob_id",
            unique=True,
            postgresql_where=text("blob_id IS NOT NULL"),
        ),
    )

    id: str = Field(default_factory=lambda: new_id("doc"), primary_key=True)
    project_id: str | None = Field(default=None, foreign_key="project.id", index=True)
    blob_id: str | None = Field(default=None, foreign_key="source_blob.id", index=True)
    path: str = Field(sa_column=Column(Text, nullable=False))
    sha256: str = Field(index=True)
    mime: str | None = None
    size_bytes: int = Field(default=0)
    doc_type: str = Field(default="unknown", index=True)
    captured_at: datetime | None = Field(default=None, index=True)
    parse_status: str = Field(default="pending", index=True)
    parse_error: str | None = Field(default=None, sa_column=Column(Text))
    meta: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    created_at: datetime = Field(default_factory=utcnow)


class SourceFragment(SQLModel, table=True):
    """A locatable slice of a source document. Every extracted requirement points here."""

    __tablename__: Any = "source_fragment"
    __table_args__ = (
        UniqueConstraint("document_id", "hash", name="uq_source_fragment_document_hash"),
    )

    id: str = Field(default_factory=lambda: new_id("frag"), primary_key=True)
    document_id: str = Field(foreign_key="source_document.id", index=True)
    locator_type: str = Field(
        index=True
    )  # xmind_node / pdf_page / docx_paragraph / xlsx_row / image_bbox
    locator: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    node_path: str | None = Field(default=None, sa_column=Column(Text))
    raw_text: str = Field(sa_column=Column(Text, nullable=False))
    normalized_text: str | None = Field(default=None, sa_column=Column(Text))
    context_text: str | None = Field(default=None, sa_column=Column(Text))
    confidence: float = Field(default=1.0)
    hash: str = Field(index=True)
    created_at: datetime = Field(default_factory=utcnow)


class QuoteObservation(TenantScoped, table=True):
    """Pricing evidence parsed from filenames / quote tables. Evidence, never ground truth."""

    __tablename__: Any = "quote_observation"
    __table_args__ = ()

    id: str = Field(default_factory=lambda: new_id("qob"), primary_key=True)
    project_id: str | None = Field(default=None, foreign_key="project.id", index=True)
    source_document_id: str | None = Field(
        default=None, foreign_key="source_document.id", index=True
    )
    raw_text: str = Field(sa_column=Column(Text, nullable=False))
    hours_min: float | None = None
    hours_max: float | None = None
    price_min: float | None = None
    price_max: float | None = None
    currency: str = Field(default="CNY")
    tax_note: str | None = None
    confidence: float = Field(default=0.5)
    created_at: datetime = Field(default_factory=utcnow)


class CandidateRequirement(TenantScoped, table=True):
    """Staging area for extraction; approved candidates become atoms / project requirements."""

    __tablename__: Any = "candidate_requirement"
    __table_args__ = (Index("ix_candidate_requirement_review", "review_status", "project_id"),)

    id: str = Field(default_factory=lambda: new_id("cand"), primary_key=True)
    project_id: str | None = Field(default=None, foreign_key="project.id", index=True)
    source_fragment_id: str | None = Field(
        default=None, foreign_key="source_fragment.id", index=True
    )
    raw_text: str = Field(sa_column=Column(Text, nullable=False))
    statement: str | None = Field(default=None, sa_column=Column(Text))
    module_path: str | None = Field(default=None, index=True)
    terminals: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    roles: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    req_type: str = Field(default="functional", index=True)
    modality: str | None = None
    status: str = Field(default="candidate", index=True)
    matched_atom_id: str | None = Field(default=None, foreign_key="atom.id", index=True)
    match_score: float | None = None
    confidence: float = Field(default=0.5)
    draft: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    review_status: str = Field(default="pending", index=True)
    review_note: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
