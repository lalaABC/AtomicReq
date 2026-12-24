from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, Index, Text, UniqueConstraint
from sqlmodel import Field

from app.models.base import TenantScoped, new_id, utcnow


class AtomFamily(TenantScoped, table=True):
    """A navigation node above atoms.

    ``kind=business_module`` nodes form the business module tree used by the
    development group and by Agent context retrieval. Legacy capability
    clusters stay as ``kind=legacy_capability_family`` for compatibility and
    must not be mixed into the module navigation.
    """

    __tablename__: Any = "atom_family"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_atom_family_tenant_code"),
        CheckConstraint(
            "kind IN ('business_module','legacy_capability_family')",
            name="ck_atom_family_kind",
        ),
        CheckConstraint("status IN ('active','archived')", name="ck_atom_family_status"),
        Index("ix_atom_family_parent_sort", "parent_id", "sort_order"),
        Index("ix_atom_family_kind_status", "kind", "status"),
        Index("ix_atom_family_tenant_path", "tenant_id", "path"),
    )

    id: str = Field(default_factory=lambda: new_id("fam"), primary_key=True)
    code: str = Field(index=True)
    name: str = Field(index=True)
    module_path: str = Field(default="未分类", index=True)
    description: str | None = Field(default=None, sa_column=Column(Text))
    parent_id: str | None = Field(default=None, foreign_key="atom_family.id", index=True)
    kind: str = Field(default="business_module", index=True)
    owner_team: str | None = Field(default=None, index=True)
    sort_order: int = Field(default=0, index=True)
    path: str | None = Field(default=None, index=True)
    is_navigable: bool = Field(default=True, index=True)
    status: str = Field(default="active", index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
