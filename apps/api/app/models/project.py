from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, Index, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.base import TenantScoped, json_col, new_id, utcnow


class ProjectRequirement(TenantScoped, table=True):
    """A project requirement from a pinned atom version or greenfield co-creation."""

    __tablename__: Any = "project_requirement"
    __table_args__ = (
        UniqueConstraint("project_id", "code", name="uq_project_requirement_code"),
        Index("ix_project_requirement_project_status", "project_id", "status"),
        Index(
            "ix_project_requirement_template",
            "capability_template_id",
            "capability_template_version_id",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("pre"), primary_key=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    code: str = Field(index=True)
    name: str
    atom_version_id: str | None = Field(default=None, foreign_key="atom_version.id", index=True)
    origin: str = Field(default="reuse", index=True)  # reuse / variant / greenfield
    custom_module_path: str | None = Field(default=None, index=True)
    description: str | None = Field(default=None, sa_column=Column(Text))
    derived_variant_id: str | None = Field(
        default=None, foreign_key="requirement_variant.id", index=True
    )
    variant_config: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    status: str = Field(default="included", index=True)
    priority: str = Field(default="P1", index=True)
    role: str | None = None
    terminal: str | None = Field(default=None, index=True)
    # AI 产出的实现分层：frontend / backend / both。人工只做确认与纠偏。
    layer: str | None = Field(default=None, index=True)
    # AI 产出的所属页面名；页面清单以它为准，缺失时才回退到模块路径派生。
    page_name: str | None = Field(default=None, index=True)
    # 该功能依赖的后端能力名称（AI 产出），用于前后端闭环核对。
    backend_dependencies: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    project_rules: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    exclusions: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    acceptance_overrides: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    estimate: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    auto_added: bool = Field(default=False, index=True)
    source_requirement_id: str | None = Field(default=None, index=True)
    dependency_id: str | None = Field(default=None, index=True)
    capability_template_id: str | None = Field(
        default=None, foreign_key="capability_template.id", index=True
    )
    capability_template_version_id: str | None = Field(
        default=None, foreign_key="capability_template_version.id", index=True
    )
    module_id: str | None = Field(default=None, foreign_key="atom_family.id", index=True)
    assembly_run_id: str | None = Field(
        default=None, foreign_key="agent_assembly_run.id", index=True
    )
    assembly_candidate_id: str | None = Field(
        default=None, foreign_key="agent_assembly_candidate.id", index=True
    )
    process_refs: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    source: str = Field(default="manual", index=True)  # manual / agent / import
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class ProjectMember(TenantScoped, table=True):
    """Explicit project participation; complements Project.owner_id for bd visibility."""

    __tablename__: Any = "project_member"
    __table_args__ = (
        UniqueConstraint("project_id", "user_id", name="uq_project_member_project_user"),
    )

    id: str = Field(default_factory=lambda: new_id("pmb"), primary_key=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    user_id: str = Field(foreign_key="app_user.id", index=True)
    created_at: datetime = Field(default_factory=utcnow)


class ProjectDeliveryItem(SQLModel, table=True):
    __tablename__: Any = "project_delivery_item"
    __table_args__ = ()

    id: str = Field(default_factory=lambda: new_id("pdi"), primary_key=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    requirement_id: str | None = Field(
        default=None, foreign_key="project_requirement.id", index=True
    )
    name: str
    shared: bool = Field(default=False)
    quantity: float = Field(default=1.0)
    estimate_components: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    shared_reason: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)


class Baseline(TenantScoped, table=True):
    """Frozen Q/S/D snapshot. Immutable; never updated in place."""

    __tablename__: Any = "baseline"
    __table_args__ = (
        UniqueConstraint("project_id", "kind", "version", name="uq_baseline_project_kind_version"),
        Index("ix_baseline_project_kind", "project_id", "kind"),
        CheckConstraint("kind IN ('Q','S','D')", name="ck_baseline_kind"),
    )

    id: str = Field(default_factory=lambda: new_id("bas"), primary_key=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    kind: str = Field(index=True)  # Q / S / D
    version: str = Field(index=True)
    snapshot: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    content_hash: str = Field(index=True)
    approved_by: str | None = None
    approved_at: datetime | None = None
    effective_at: datetime | None = None
    created_at: datetime = Field(default_factory=utcnow)


class BaselineItem(TenantScoped, table=True):
    """Query projection of a frozen baseline requirement.

    Derived from the snapshot; never edited on its own.
    """

    __tablename__: Any = "baseline_item"
    __table_args__ = (
        UniqueConstraint("baseline_id", "code", name="uq_baseline_item_code"),
        Index("ix_baseline_item_atom_version", "atom_id", "atom_version_id"),
        Index("ix_baseline_item_project", "project_id", "baseline_id"),
    )

    id: str = Field(default_factory=lambda: new_id("bit"), primary_key=True)
    baseline_id: str = Field(foreign_key="baseline.id", index=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    requirement_id: str | None = Field(
        default=None, foreign_key="project_requirement.id", index=True
    )
    atom_id: str | None = Field(default=None, foreign_key="atom.id", index=True)
    atom_version_id: str | None = Field(default=None, foreign_key="atom_version.id", index=True)
    code: str = Field(index=True)
    name: str | None = None
    status: str | None = None
    priority: str | None = None
    role: str | None = None
    terminal: str | None = None
    variant_config: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    estimate: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    estimate_total: float = Field(default=0.0)
    created_at: datetime = Field(default_factory=utcnow)


class ChangeRequest(TenantScoped, table=True):
    __tablename__: Any = "change_request"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','submitted','approved','rejected','effective')",
            name="ck_change_request_status",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("chg"), primary_key=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    baseline_id: str | None = Field(default=None, foreign_key="baseline.id", index=True)
    source: str | None = None
    reason: str | None = Field(default=None, sa_column=Column(Text))
    diff: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    impact: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    approval: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    status: str = Field(default="draft", index=True)
    effective_at: datetime | None = None
    created_at: datetime = Field(default_factory=utcnow)
