from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlmodel import Field

from app.models.base import TenantScoped, json_col, new_id, utcnow


class BusinessProcess(TenantScoped, table=True):
    """Stable identity of a reusable business process."""

    __tablename__: Any = "business_process"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_business_process_tenant_code"),
        Index("ix_business_process_module_status", "module_id", "status"),
        Index("ix_business_process_current_version_id", "current_version_id"),
        CheckConstraint(
            "status IN ('draft','active','archived')", name="ck_business_process_status"
        ),
    )

    id: str = Field(default_factory=lambda: new_id("bp"), primary_key=True)
    code: str = Field(index=True)
    name: str = Field(index=True)
    module_id: str | None = Field(default=None, foreign_key="atom_family.id", index=True)
    scope: str = Field(default="universal", index=True)
    status: str = Field(default="draft", index=True)
    current_version_id: str | None = Field(
        default=None,
        sa_column=Column(
            String,
            ForeignKey(
                "business_process_version.id",
                use_alter=True,
                name="fk_business_process_current_version",
            ),
            nullable=True,
        ),
    )
    owner_team: str | None = Field(default=None, index=True)
    description: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class BusinessProcessVersion(TenantScoped, table=True):
    """Immutable process content version."""

    __tablename__: Any = "business_process_version"
    __table_args__ = (
        UniqueConstraint("process_id", "semver", name="uq_business_process_version_semver"),
        Index("ix_business_process_version_process_status", "process_id", "status"),
        CheckConstraint(
            "status IN ('draft','review','published','deprecated')",
            name="ck_business_process_version_status",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("bpv"), primary_key=True)
    process_id: str = Field(foreign_key="business_process.id", index=True)
    semver: str = Field(index=True)
    status: str = Field(default="published", index=True)
    description: str | None = Field(default=None, sa_column=Column(Text))
    sla_policy: str | None = Field(default=None, sa_column=Column(Text))
    content_hash: str = Field(index=True)
    supersedes_id: str | None = Field(
        default=None, foreign_key="business_process_version.id", index=True
    )
    published_at: datetime | None = Field(default=None, index=True)
    published_by: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


class BusinessProcessStep(TenantScoped, table=True):
    """One step of a process version. Atom/template references are optional."""

    __tablename__: Any = "business_process_step"
    __table_args__ = (
        UniqueConstraint("process_version_id", "seq", name="uq_business_process_step_seq"),
        CheckConstraint(
            "step_type IN ('requirement','approval','notification','decision','handoff')",
            name="ck_business_process_step_type",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("bps"), primary_key=True)
    process_version_id: str = Field(foreign_key="business_process_version.id", index=True)
    seq: int = Field(default=1)
    step_key: str = Field(index=True)
    step_type: str = Field(default="requirement", index=True)
    atom_version_id: str | None = Field(default=None, foreign_key="atom_version.id", index=True)
    capability_template_id: str | None = Field(
        default=None, foreign_key="capability_template.id", index=True
    )
    role: str | None = Field(default=None, index=True)
    terminal: str | None = Field(default=None, index=True)
    condition: str | None = Field(default=None, sa_column=Column(Text))
    rule_refs: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    inputs: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    outputs: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    optional: bool = Field(default=False)
    next_step_key: str | None = Field(default=None, index=True)
    reject_branch: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)


class ProjectProcessConfig(TenantScoped, table=True):
    """Project-level selection/parameter override for a process."""

    __tablename__: Any = "project_process_config"
    __table_args__ = (
        UniqueConstraint("project_id", "process_id", name="uq_project_process_config"),
        Index("ix_project_process_config_project", "project_id", "enabled"),
    )

    id: str = Field(default_factory=lambda: new_id("ppc"), primary_key=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    process_id: str = Field(foreign_key="business_process.id", index=True)
    process_version_id: str = Field(foreign_key="business_process_version.id", index=True)
    params: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    enabled: bool = Field(default=True, index=True)
    note: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


updated_at: datetime = Field(default_factory=utcnow)


class ProjectFlow(TenantScoped, table=True):
    """项目级业务流程：AI 提议草稿或人工新增，人工确认后才生效。

    与 `project_process_config`（挂载公司标准流程的参数覆盖）不同，本表承载
    尚未进入标准资产库的项目专属流程，AI 只能写 draft，不得直接 confirmed。
    """

    __tablename__: Any = "project_flow"
    __table_args__ = (
        UniqueConstraint("project_id", "flow_key", name="uq_project_flow_key"),
        Index("ix_project_flow_project_status", "project_id", "status"),
        CheckConstraint(
            "status IN ('draft','confirmed','archived')", name="ck_project_flow_status"
        ),
        CheckConstraint("source IN ('agent','manual')", name="ck_project_flow_source"),
    )

    id: str = Field(default_factory=lambda: new_id("pfl"), primary_key=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    flow_key: str = Field(index=True)
    title: str
    steps: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    related_requirement_codes: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    source: str = Field(default="agent", index=True)
    status: str = Field(default="draft", index=True)
    assembly_run_id: str | None = Field(
        default=None, foreign_key="agent_assembly_run.id", index=True
    )
    note: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
