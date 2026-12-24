from datetime import datetime
from typing import Any

from sqlalchemy import Column, Index, Text, text
from sqlmodel import Field

from app.models.base import TenantScoped, json_col, utcnow


class AtomSearch(TenantScoped, table=True):
    """Denormalized search projection, rebuilt on publish / deprecate."""

    __tablename__: Any = "atom_search"
    __table_args__ = (
        Index(
            "ix_atom_search_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        Index(
            "ix_atom_search_text_trgm",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
        Index(
            "ix_atom_search_tokens_tsv",
            text("to_tsvector('simple', tokens)"),
            postgresql_using="gin",
        ),
    )

    atom_id: str = Field(foreign_key="atom.id", primary_key=True)
    version_id: str = Field(foreign_key="atom_version.id", index=True)
    code: str = Field(index=True)
    name: str = Field(index=True)
    aliases: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    tags: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    module_path: str = Field(default="未分类", index=True)
    family_id: str | None = Field(default=None, foreign_key="atom_family.id", index=True)
    module_id: str | None = Field(default=None, foreign_key="atom_family.id", index=True)
    capability_template_ids: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    object_type: str | None = Field(default=None, index=True)
    quality_score: float = Field(default=0.0, index=True)
    domain_tags: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    capability: str | None = Field(default=None, index=True)
    subcapability: str | None = Field(default=None, index=True)
    industry: str | None = Field(default=None, index=True)
    requirement_type: str | None = Field(default=None, index=True)
    terminals: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    roles: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    statement: str = Field(sa_column=Column(Text, nullable=False))
    variant_labels: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    status: str = Field(default="published", index=True)
    search_text: str = Field(sa_column=Column(Text, nullable=False))
    tokens: str = Field(default="", sa_column=Column(Text, nullable=False))
    updated_at: datetime = Field(default_factory=utcnow)
