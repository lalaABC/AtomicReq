from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, Index, Text, UniqueConstraint
from sqlmodel import Field

from app.models.base import TenantScoped, json_col, new_id, utcnow


class Prototype(TenantScoped, table=True):
    """A generated prototype project owned by a tenant and a deal/project.

    页面 HTML 与规格落在文件系统
    `<数据根>/tenants/<tenant_id>/projects/<project_id>/prototypes/<id>/`；
    本表只存索引与状态，让列表、权限、审计不再依赖扫描目录。
    """

    __tablename__: Any = "prototype"
    __table_args__ = (
        Index("ix_prototype_project_status", "project_id", "status"),
        UniqueConstraint("tenant_id", "project_id", "name", name="uq_prototype_project_name"),
        CheckConstraint(
            "status IN ('draft','generating','ready','failed','archived')",
            name="ck_prototype_status",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("prt"), primary_key=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    name: str
    status: str = Field(default="draft", index=True)
    package_version: str | None = Field(default=None, index=True)
    page_count: int = Field(default=0)
    channels: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    locked_pages: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    created_by: str | None = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow, index=True)


class PrototypeAnnotation(TenantScoped, table=True):
    """Human note pinned to a page element (selector + rect)."""

    __tablename__: Any = "prototype_annotation"
    __table_args__ = (Index("ix_prototype_annotation_page", "prototype_id", "page_id"),)

    id: str = Field(default_factory=lambda: new_id("pan"), primary_key=True)
    prototype_id: str = Field(foreign_key="prototype.id", index=True)
    page_id: str = Field(index=True)
    selector: str = Field(sa_column=Column(Text, nullable=False))
    rect: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    note: str = Field(default="", sa_column=Column(Text, nullable=False, default=""))
    status: str = Field(default="open", index=True)
    author_id: str | None = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class PrototypeRun(TenantScoped, table=True):
    """One plan/generate/spec attempt, including the approved plan hash.

    审批绑定到 run：生成时只接受 run_id + 与库内一致的 plan_hash，不再信任
    客户端传来的 `planApproved: true`。
    """

    __tablename__: Any = "prototype_run"
    __table_args__ = (
        Index("ix_prototype_run_proto_status", "prototype_id", "status"),
        CheckConstraint(
            "status IN ('pending','proposed','approved','running','completed','failed')",
            name="ck_prototype_run_status",
        ),
        CheckConstraint(
            "mode IN ('plan','generate','spec')",
            name="ck_prototype_run_mode",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("prun"), primary_key=True)
    prototype_id: str = Field(foreign_key="prototype.id", index=True)
    mode: str = Field(default="plan", index=True)
    status: str = Field(default="pending", index=True)
    plan: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    plan_hash: str | None = Field(default=None, index=True)
    approved_by: str | None = Field(default=None, index=True)
    approved_at: datetime | None = None
    output: str | None = None
    error: str | None = Field(default=None, sa_column=Column(Text))
    created_by: str | None = Field(default=None, index=True)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime = Field(default_factory=utcnow)
