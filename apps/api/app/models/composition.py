from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.base import TenantScoped, json_col, new_id, utcnow


class CompositionTemplate(TenantScoped, table=True):
    """A reusable bundle of atoms, e.g. 登录-微信+手机号 / 标准电商小程序."""

    __tablename__: Any = "composition_template"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_composition_template_tenant_code"),
        CheckConstraint(
            "status IN ('active','archived')",
            name="ck_composition_template_status",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("ctpl"), primary_key=True)
    code: str = Field(index=True)
    name: str = Field(index=True)
    description: str | None = Field(default=None, sa_column=Column(Text))
    version: str = Field(default="1.0.0")
    status: str = Field(default="active", index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class CompositionItem(SQLModel, table=True):
    """One pinned atom version inside a composition template.

    group_key + group_type model alternatives:
      group_type=required    -> always included
      group_type=optional    -> included only when requested
      group_type=alternative -> choose one default item per group_key
    """

    __tablename__: Any = "composition_item"
    __table_args__ = (
        UniqueConstraint("template_id", "atom_version_id", "group_key", name="uq_composition_item"),
        CheckConstraint(
            "group_type IN ('required','optional','alternative')",
            name="ck_composition_item_group_type",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("citem"), primary_key=True)
    template_id: str = Field(foreign_key="composition_template.id", index=True)
    atom_id: str = Field(foreign_key="atom.id", index=True)
    atom_version_id: str = Field(foreign_key="atom_version.id", index=True)
    group_key: str = Field(default="default", index=True)
    group_type: str = Field(default="required", index=True)
    is_default: bool = Field(default=False)
    variant_config: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    quantity: float = Field(default=1.0)
    sort_order: int = Field(default=0)
    notes: str | None = Field(default=None, sa_column=Column(Text))
