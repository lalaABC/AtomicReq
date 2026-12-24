from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, Index, Text, UniqueConstraint
from sqlmodel import Field

from app.models.base import TenantScoped, json_col, new_id, utcnow


class IndustrySolution(TenantScoped, table=True):
    """L1 industry baseline solution composed of module variants, rules, and flows."""

    __tablename__: Any = "industry_solution"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_industry_solution_tenant_code"),
        CheckConstraint(
            "status IN ('draft','active','archived')",
            name="ck_industry_solution_status",
        ),
        Index("ix_industry_solution_tenant_industry", "tenant_id", "industry_name"),
        Index("ix_industry_solution_tenant_status", "tenant_id", "status"),
    )

    id: str = Field(default_factory=lambda: new_id("sol"), primary_key=True)
    industry_name: str = Field(index=True)
    code: str = Field(index=True)
    name: str = Field(index=True)
    description: str | None = Field(default=None, sa_column=Column(Text))
    terminals: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    tech_stack: Any = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    disabled_atom_codes: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    rule_ids: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    flow_ids: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    status: str = Field(default="draft", index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow, index=True)


class ModuleVariant(TenantScoped, table=True):
    """L2 feature module variant packaging standard features by feature group."""

    __tablename__: Any = "module_variant"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_module_variant_tenant_code"),
        CheckConstraint(
            "status IN ('draft','active','archived')",
            name="ck_module_variant_status",
        ),
        Index("ix_module_variant_tenant_module", "tenant_id", "module_id"),
        Index("ix_module_variant_tenant_status", "tenant_id", "status"),
    )

    id: str = Field(default_factory=lambda: new_id("mvr"), primary_key=True)
    module_id: str | None = Field(default=None, foreign_key="atom_family.id", index=True)
    code: str = Field(index=True)
    name: str = Field(index=True)
    diff_note: str | None = Field(default=None, sa_column=Column(Text))
    tech_stack: Any = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    status: str = Field(default="draft", index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow, index=True)


class ModuleVariantItem(TenantScoped, table=True):
    """A standard feature (L3 atom + version) assembled inside a module variant."""

    __tablename__: Any = "module_variant_item"
    __table_args__ = (
        UniqueConstraint(
            "module_variant_id", "atom_id", name="uq_module_variant_item_variant_atom"
        ),
        CheckConstraint(
            "requirement_mode IN ('required','optional')",
            name="ck_module_variant_item_requirement_mode",
        ),
        Index("ix_module_variant_item_variant_sort", "module_variant_id", "sort_order"),
        Index("ix_module_variant_item_tenant_atom", "tenant_id", "atom_id"),
    )

    id: str = Field(default_factory=lambda: new_id("mvi"), primary_key=True)
    module_variant_id: str = Field(foreign_key="module_variant.id", index=True)
    atom_id: str = Field(foreign_key="atom.id", index=True)
    atom_version_id: str = Field(foreign_key="atom_version.id", index=True)
    feature_group: str = Field(default="默认分组", index=True)
    requirement_mode: str = Field(default="required", index=True)
    sort_order: int = Field(default=0, index=True)
    local_estimate_override: dict | None = Field(default=None, sa_column=json_col(nullable=True))


class SolutionModuleBinding(TenantScoped, table=True):
    """Binding linking a module variant into an industry solution."""

    __tablename__: Any = "solution_module_binding"
    __table_args__ = (
        UniqueConstraint(
            "solution_id", "module_variant_id", name="uq_solution_module_binding_pair"
        ),
        Index("ix_solution_module_binding_solution_sort", "solution_id", "sort_order"),
        Index("ix_solution_module_binding_tenant_variant", "tenant_id", "module_variant_id"),
    )

    id: str = Field(default_factory=lambda: new_id("smb"), primary_key=True)
    solution_id: str = Field(foreign_key="industry_solution.id", index=True)
    module_variant_id: str = Field(foreign_key="module_variant.id", index=True)
    sort_order: int = Field(default=0, index=True)
