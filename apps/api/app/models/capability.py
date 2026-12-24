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
    text,
)
from sqlmodel import Field

from app.models.base import TenantScoped, json_col, new_id, utcnow


class CapabilityTemplate(TenantScoped, table=True):
    """A cross-module behavior pattern, e.g. export data / view list.

    This is deliberately separate from ``composition_template`` (an atom
    bundle) and from ``atom_family`` (navigation / capability cluster).
    """

    __tablename__: Any = "capability_template"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_capability_template_tenant_code"),
        Index("ix_capability_template_action_status", "action_key", "status"),
        Index("ix_capability_template_module_status", "module_path", "status"),
        Index(
            "ix_capability_template_current_version_id",
            "current_version_id",
        ),
        CheckConstraint(
            "status IN ('draft','active','archived')",
            name="ck_capability_template_status",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("ctmpl"), primary_key=True)
    code: str = Field(index=True)
    name: str = Field(index=True)
    action_key: str = Field(index=True)
    category: str = Field(default="general", index=True)
    description: str | None = Field(default=None, sa_column=Column(Text))
    owner_team: str | None = Field(default=None, index=True)
    status: str = Field(default="draft", index=True)
    version: str = Field(default="1.0.0")
    current_version_id: str | None = Field(
        default=None,
        sa_column=Column(
            String,
            ForeignKey(
                "capability_template_version.id",
                use_alter=True,
                name="fk_capability_template_current_version",
            ),
            nullable=True,
        ),
    )
    module_path: str = Field(default="通用/能力模板", index=True)
    object_schema: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    role_schema: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    terminal_schema: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    config_schema: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    default_config: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    acceptance_template: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    estimate_model: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    rule_slots: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    process_slots: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    intent_patterns: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    examples: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class CapabilityTemplateVersion(TenantScoped, table=True):
    """Immutable snapshot of a capability template definition."""

    __tablename__: Any = "capability_template_version"
    __table_args__ = (
        UniqueConstraint("template_id", "semver", name="uq_capability_template_version_semver"),
        Index("ix_capability_template_version_template_status", "template_id", "status"),
        CheckConstraint(
            "status IN ('draft','review','published','deprecated')",
            name="ck_capability_template_version_status",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("ctv"), primary_key=True)
    template_id: str = Field(foreign_key="capability_template.id", index=True)
    semver: str = Field(index=True)
    status: str = Field(default="published", index=True)
    object_schema: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    role_schema: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    terminal_schema: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    config_schema: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    default_config: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    acceptance_template: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    estimate_model: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    rule_slots: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    process_slots: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    intent_patterns: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    examples: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    content_hash: str = Field(index=True)
    supersedes_id: str | None = Field(
        default=None, foreign_key="capability_template_version.id", index=True
    )
    published_at: datetime | None = Field(default=None, index=True)
    published_by: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


class AtomCapabilityBinding(TenantScoped, table=True):
    """A proposed/active link between an atom identity and a capability template."""

    __tablename__: Any = "atom_capability_binding"
    __table_args__ = (
        UniqueConstraint(
            "atom_id", "template_id", "object_type", name="uq_atom_capability_binding"
        ),
        Index(
            "ix_atom_capability_binding_template_object",
            "template_id",
            "object_type",
            "status",
        ),
        Index("ix_atom_capability_binding_atom_status", "atom_id", "status"),
        Index(
            "uq_atom_capability_binding_primary",
            "atom_id",
            unique=True,
            postgresql_where=text("is_primary AND status <> 'rejected'"),
        ),
        CheckConstraint(
            "status IN ('proposed','active','rejected')",
            name="ck_atom_capability_binding_status",
        ),
        CheckConstraint(
            "review_status IN ('pending','approved','rejected')",
            name="ck_atom_capability_binding_review_status",
        ),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_atom_capability_binding_confidence",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("acb"), primary_key=True)
    atom_id: str = Field(foreign_key="atom.id", index=True)
    template_id: str = Field(foreign_key="capability_template.id", index=True)
    template_version_id: str | None = Field(
        default=None, foreign_key="capability_template_version.id", index=True
    )
    object_type: str = Field(default="", index=True)
    object_label: str | None = None
    slot_values: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    is_primary: bool = Field(default=True, index=True)
    confidence: float = Field(default=0.5)
    source: str = Field(default="rule", index=True)
    status: str = Field(default="proposed", index=True)
    review_status: str = Field(default="pending", index=True)
    review_note: str | None = Field(default=None, sa_column=Column(Text))
    reviewed_by: str | None = Field(default=None, index=True)
    reviewed_at: datetime | None = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
