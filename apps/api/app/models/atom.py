from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, Index, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.base import TenantScoped, json_col, new_id, utcnow


class Atom(TenantScoped, table=True):
    """Stable requirement identity. Content lives in AtomVersion."""

    __tablename__: Any = "atom"
    __table_args__ = (
        Index("ix_atom_module_status", "module_path", "status"),
        Index("ix_atom_business_module_status", "module_id", "status"),
        UniqueConstraint("tenant_id", "code", name="uq_atom_tenant_code"),
        CheckConstraint(
            "status IN ('draft','published','deprecated','archived')",
            name="ck_atom_status",
        ),
        CheckConstraint(
            "reuse_scope IN ('generic','industry','customer')",
            name="ck_atom_reuse_scope",
        ),
        CheckConstraint(
            "stability IN ('stable','evolving','experimental')",
            name="ck_atom_stability",
        ),
        CheckConstraint(
            "complexity IN ('simple','medium','complex')",
            name="ck_atom_complexity",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("atm"), primary_key=True)
    code: str = Field(index=True)
    name: str = Field(index=True)
    aliases: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    tags: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    owner_id: str | None = Field(default=None, index=True)
    family_id: str | None = Field(default=None, foreign_key="atom_family.id", index=True)
    module_id: str | None = Field(default=None, foreign_key="atom_family.id", index=True)
    domain: str | None = Field(default=None, index=True)
    module_path: str = Field(default="未分类", index=True)
    reuse_scope: str = Field(default="generic", index=True)  # generic/industry/customer
    stability: str = Field(default="stable", index=True)  # stable/evolving/experimental
    complexity: str = Field(default="medium", index=True)  # simple/medium/complex
    quality_score: float = Field(default=0.0, index=True)
    status: str = Field(default="draft", index=True)
    current_version_id: str | None = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow, index=True)


class AtomVersion(TenantScoped, table=True):
    """Immutable once published. New content always creates a new row."""

    __tablename__: Any = "atom_version"
    __table_args__ = (
        UniqueConstraint("atom_id", "semver", name="uq_atom_version_semver"),
        Index("ix_atom_version_atom_status", "atom_id", "status"),
        CheckConstraint(
            "status IN ('draft','review','published','deprecated')",
            name="ck_atom_version_status",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("atv"), primary_key=True)
    atom_id: str = Field(foreign_key="atom.id", index=True)
    semver: str = Field(index=True)
    status: str = Field(default="draft", index=True)
    statement: str = Field(sa_column=Column(Text, nullable=False))
    scope: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    content: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    rules: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    exclusions: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    estimate: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    acceptance: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    content_hash: str = Field(index=True)
    supersedes_id: str | None = Field(default=None, foreign_key="atom_version.id", index=True)
    published_at: datetime | None = Field(default=None, index=True)
    published_by: str | None = None
    created_by: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


class AtomDependency(SQLModel, table=True):
    __tablename__: Any = "atom_dependency"
    __table_args__ = (
        Index(
            "uq_atom_dependency_edge",
            "source_version_id",
            "target_atom_id",
            "target_version_id",
            "type",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(
            "strength >= 0 AND strength <= 1",
            name="ck_atom_dependency_strength",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("dep"), primary_key=True)
    source_version_id: str = Field(foreign_key="atom_version.id", index=True)
    target_atom_id: str = Field(foreign_key="atom.id", index=True)
    target_version_id: str | None = Field(default=None, foreign_key="atom_version.id", index=True)
    type: str = Field(
        default="required", index=True
    )  # required/conditional/exclusive/alternative/shared/composite
    condition: str | None = Field(default=None, sa_column=Column(Text))
    status: str = Field(default="active", index=True)
    strength: float = Field(default=0.8, ge=0, le=1)
    auto_include: bool = Field(default=False, index=True)
    source: str = Field(default="manual", index=True)  # manual / inferred / cooccurrence
    rationale: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)


class DeliveryCapability(TenantScoped, table=True):
    __tablename__: Any = "delivery_capability"

    id: str = Field(default_factory=lambda: new_id("cap"), primary_key=True)
    name: str = Field(index=True)
    version: str = Field(default="1.0.0")
    terminals: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    reusable_scope: str | None = Field(default=None, sa_column=Column(Text))
    config_work: str | None = Field(default=None, sa_column=Column(Text))
    dev_boundary: str | None = Field(default=None, sa_column=Column(Text))
    limits: str | None = Field(default=None, sa_column=Column(Text))
    verified_by: str | None = None
    verified_at: datetime | None = None
    created_at: datetime = Field(default_factory=utcnow)


class VariantOption(SQLModel, table=True):
    """Configurable option inside an atom version. No new identity; only delta vs default."""

    __tablename__: Any = "variant_option"
    __table_args__ = (UniqueConstraint("atom_version_id", "key", name="uq_variant_option_key"),)

    id: str = Field(default_factory=lambda: new_id("var"), primary_key=True)
    atom_version_id: str = Field(foreign_key="atom_version.id", index=True)
    key: str = Field(index=True)
    name: str
    type: str = Field(
        default="single_select"
    )  # single_select/multi_select/boolean/number/controlled_text
    required: bool = Field(default=False)
    default_value: Any = Field(default=None, sa_column=json_col(nullable=True))
    options: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    rules: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    estimate_delta: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    acceptance_delta: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    created_at: datetime = Field(default_factory=utcnow)


class RequirementVariant(TenantScoped, table=True):
    """Derived variant: base atom version + structured delta. Can be promoted to a new version."""

    __tablename__: Any = "requirement_variant"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_requirement_variant_tenant_code"),
    )

    id: str = Field(default_factory=lambda: new_id("rvr"), primary_key=True)
    code: str = Field(index=True)
    name: str = Field(index=True)
    base_atom_version_id: str = Field(foreign_key="atom_version.id", index=True)
    project_id: str | None = Field(default=None, foreign_key="project.id", index=True)
    variant_kind: str = Field(default="customer")  # customer/industry/phase/simplified/enhancement
    delta: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    status: str = Field(default="draft", index=True)
    rationale: str | None = Field(default=None, sa_column=Column(Text))
    merge_status: str = Field(default="not_merged", index=True)
    promoted_to_version_id: str | None = Field(
        default=None, foreign_key="atom_version.id", index=True
    )
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
