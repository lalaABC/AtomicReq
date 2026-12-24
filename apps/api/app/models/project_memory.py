from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, Index, String, Text, text
from sqlmodel import Field

from app.models.base import TenantScoped, json_col, new_id, utcnow


class ProjectMemory(TenantScoped, table=True):
    """A single auditable project fact, decision or preference.

    Rows are never physically deleted: supersede or withdraw instead, and every
    transition goes through the audit trail. `scope_key` 是主题槽位键：同主题
    写入新版本时，旧 active 条目在同一事务内置为 superseded（取代链）。
    """

    __tablename__: Any = "project_memory"
    __table_args__ = (
        Index("ix_project_memory_project_status", "project_id", "status"),
        # 同主题取代链的查询索引：只索引 active 且带槽位键的行。
        Index(
            "ix_project_memory_project_scope_active",
            "project_id",
            "scope_key",
            postgresql_where=text("status = 'active' AND scope_key IS NOT NULL"),
        ),
        # 每个项目只允许一条生效的系统档案事实；并发初始化由数据库兜底。
        # 谓词必须与迁移 c5d6e7f8a9b0 和服务里的 ON CONFLICT 推断条件一致；
        # 被取代（superseded）的旧档案行让出唯一坑位，新档案才能落库。
        Index(
            "uq_project_memory_profile",
            "project_id",
            unique=True,
            postgresql_where=text(
                "status = 'active' AND source = 'system' "
                "AND source_ref->>'kind' = 'project_profile'"
            ),
        ),
        CheckConstraint(
            "category IN ('fact','decision','exclusion','waiver','preference')",
            name="ck_project_memory_category",
        ),
        CheckConstraint(
            "status IN ('pending','active','rejected','superseded','withdrawn')",
            name="ck_project_memory_status",
        ),
        CheckConstraint(
            "source IN ('system','human','ai','question','candidate_reject','closure_review')",
            name="ck_project_memory_source",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("pmem"), primary_key=True)
    # NULL means tenant-level; this first cut never writes such rows.
    # project_id 的查询由复合索引 (project_id, status) 的左前缀覆盖，不另建单列索引。
    project_id: str | None = Field(default=None, foreign_key="project.id")
    category: str
    content: str = Field(sa_column=Column(Text, nullable=False))
    status: str = Field(default="pending")
    source: str
    source_ref: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    supersedes_id: str | None = Field(default=None, foreign_key="project_memory.id")
    # L1 目录索引的一句话标题；迁移为存量行回填正文首行前 80 字。
    title: str = Field(
        default="",
        sa_column=Column(String(120), nullable=False, server_default=""),
    )
    # 主题槽位键：profile:project / question:<hash> / exclusion:<slug> / waiver:<fp> / topic:<slug>
    scope_key: str | None = Field(default=None, max_length=160)
    proposed_by: str | None = None
    confirmed_by: str | None = None
    confirmed_at: datetime | None = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
