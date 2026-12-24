from datetime import datetime
from typing import Any

from sqlalchemy import Index, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.base import new_id, utcnow


class Tenant(SQLModel, table=True):
    __tablename__: Any = "tenant"

    id: str = Field(default_factory=lambda: new_id("ten"), primary_key=True)
    code: str = Field(unique=True, index=True)
    name: str
    status: str = Field(default="active", index=True)
    created_at: datetime = Field(default_factory=utcnow)


class AppUser(SQLModel, table=True):
    __tablename__: Any = "app_user"
    __table_args__ = (
        UniqueConstraint("tenant_id", "email", name="uq_app_user_tenant_email"),
        Index("ix_app_user_tenant_role", "tenant_id", "role"),
    )

    id: str = Field(default_factory=lambda: new_id("usr"), primary_key=True)
    tenant_id: str = Field(foreign_key="tenant.id", index=True)
    email: str = Field(index=True)
    display_name: str = ""
    hashed_password: str
    role: str = Field(default="pm", index=True)
    department: str | None = Field(default=None, index=True)
    is_active: bool = Field(default=True)
    is_superuser: bool = Field(default=False)
    created_at: datetime = Field(default_factory=utcnow)
    last_login_at: datetime | None = None
