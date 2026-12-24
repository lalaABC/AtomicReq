from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, Column, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

JSONType = JSON().with_variant(JSONB(), "postgresql")


class TenantScoped(SQLModel):
    """Fields shared by every tenant-owned top-level entity."""

    tenant_id: str = Field(foreign_key="tenant.id", index=True)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:24]}"


def utcnow() -> datetime:
    return datetime.now(UTC)


def json_col(*, nullable: bool = True, default=None):
    kwargs: dict[str, Any] = {"nullable": nullable}
    if default is not None:
        kwargs["default"] = default
    return Column(JSONType, **kwargs)


def text_col(*, nullable: bool = True):
    return Column(Text, nullable=nullable)
