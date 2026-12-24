from datetime import datetime
from typing import Any

from sqlalchemy import Column, Index, Text
from sqlmodel import Field

from app.models.base import TenantScoped, json_col, new_id, utcnow


class AuditEvent(TenantScoped, table=True):
    __tablename__: Any = "audit_event"
    __table_args__ = (Index("ix_audit_event_object", "object_type", "object_id"),)

    id: str = Field(default_factory=lambda: new_id("aud"), primary_key=True)
    actor_id: str = Field(index=True)
    role: str = Field(index=True)
    at: datetime = Field(default_factory=utcnow, index=True)
    object_type: str = Field(index=True)
    object_id: str = Field(index=True)
    action: str = Field(index=True)
    before: dict | None = Field(default=None, sa_column=json_col(nullable=True))
    after: dict | None = Field(default=None, sa_column=json_col(nullable=True))
    reason: str | None = Field(default=None, sa_column=Column(Text))
