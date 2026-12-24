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


class BusinessRule(TenantScoped, table=True):
    """Stable identity of a reusable business rule."""

    __tablename__: Any = "business_rule"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_business_rule_tenant_code"),
        Index("ix_business_rule_type_status", "rule_type", "status"),
        Index("ix_business_rule_scope_status", "scope", "status"),
        Index("ix_business_rule_current_version_id", "current_version_id"),
        CheckConstraint("status IN ('draft','active','archived')", name="ck_business_rule_status"),
    )

    id: str = Field(default_factory=lambda: new_id("br"), primary_key=True)
    code: str = Field(index=True)
    name: str = Field(index=True)
    rule_type: str = Field(index=True)
    scope: str = Field(default="universal", index=True)
    status: str = Field(default="draft", index=True)
    current_version_id: str | None = Field(
        default=None,
        sa_column=Column(
            String,
            ForeignKey(
                "business_rule_version.id",
                use_alter=True,
                name="fk_business_rule_current_version",
            ),
            nullable=True,
        ),
    )
    owner_team: str | None = Field(default=None, index=True)
    description: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class BusinessRuleVersion(TenantScoped, table=True):
    """Immutable rule content version."""

    __tablename__: Any = "business_rule_version"
    __table_args__ = (
        UniqueConstraint("rule_id", "semver", name="uq_business_rule_version_semver"),
        Index("ix_business_rule_version_rule_status", "rule_id", "status"),
        Index("ix_business_rule_version_applies", "applies_to_type", "applies_to_id"),
        CheckConstraint(
            "status IN ('draft','review','published','deprecated')",
            name="ck_business_rule_version_status",
        ),
        CheckConstraint(
            "severity IN ('blocking','warning','info')",
            name="ck_business_rule_version_severity",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("brv"), primary_key=True)
    rule_id: str = Field(foreign_key="business_rule.id", index=True)
    semver: str = Field(index=True)
    status: str = Field(default="published", index=True)
    statement: str = Field(sa_column=Column(Text, nullable=False))
    parameter_schema: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    default_params: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    applies_to_type: str | None = Field(default=None, index=True)
    applies_to_id: str | None = Field(default=None, index=True)
    severity: str = Field(default="warning", index=True)
    examples: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    content_hash: str = Field(index=True)
    supersedes_id: str | None = Field(
        default=None, foreign_key="business_rule_version.id", index=True
    )
    published_at: datetime | None = Field(default=None, index=True)
    published_by: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


class BusinessRuleBinding(TenantScoped, table=True):
    """Attach a rule version to a template/atom/module/process/project target."""

    __tablename__: Any = "business_rule_binding"
    __table_args__ = (
        UniqueConstraint(
            "rule_version_id",
            "target_type",
            "target_id",
            name="uq_business_rule_binding_target",
        ),
        Index("ix_business_rule_binding_target", "target_type", "target_id"),
        CheckConstraint(
            "target_type IN ("
            "'capability_template','atom','module','process','project','industry_solution')",
            name="ck_business_rule_binding_target_type",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("brb"), primary_key=True)
    rule_version_id: str = Field(foreign_key="business_rule_version.id", index=True)
    target_type: str = Field(index=True)
    target_id: str = Field(index=True)
    condition: str | None = Field(default=None, sa_column=Column(Text))
    priority: int = Field(default=0, index=True)
    required: bool = Field(default=True, index=True)
    created_at: datetime = Field(default_factory=utcnow)


class ProjectRuleConfig(TenantScoped, table=True):
    """Project-level parameter overrides for a rule version."""

    __tablename__: Any = "project_rule_config"
    __table_args__ = (
        UniqueConstraint("project_id", "rule_id", name="uq_project_rule_config"),
        Index("ix_project_rule_config_project", "project_id", "enabled"),
    )

    id: str = Field(default_factory=lambda: new_id("prc"), primary_key=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    rule_id: str = Field(foreign_key="business_rule.id", index=True)
    rule_version_id: str = Field(foreign_key="business_rule_version.id", index=True)
    params: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    enabled: bool = Field(default=True, index=True)
    note: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
