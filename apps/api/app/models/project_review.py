from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, Index, Text, UniqueConstraint, text
from sqlmodel import Field

from app.models.base import TenantScoped, json_col, new_id, utcnow


class ProjectReview(TenantScoped, table=True):
    """One locked requirement snapshot submitted for reviewer approval."""

    __tablename__: Any = "project_review"
    __table_args__ = (
        UniqueConstraint("project_id", "version", name="uq_project_review_version"),
        UniqueConstraint("baseline_id", name="uq_project_review_baseline"),
        Index("ix_project_review_project_status", "project_id", "status"),
        Index(
            "uq_project_review_one_submitted",
            "project_id",
            unique=True,
            postgresql_where=text("status = 'submitted'"),
        ),
        CheckConstraint(
            "status IN ('pending_approval','submitted','approved','rejected')",
            name="ck_project_review_status",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("prev"), primary_key=True)
    project_id: str = Field(foreign_key="project.id", index=True)
    baseline_id: str = Field(foreign_key="baseline.id", index=True)
    version: int = Field(default=1, index=True)
    status: str = Field(default="submitted", index=True)
    submitted_by: str | None = Field(default=None, index=True)
    submitted_at: datetime | None = None
    reviewed_by: str | None = Field(default=None, index=True)
    reviewed_at: datetime | None = None
    comment: str | None = Field(default=None, sa_column=Column(Text))
    baseline_hash: str = Field(index=True)
    approved_snapshot: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    approved_hash: str | None = Field(default=None, index=True)
    total_hours_before: float = Field(default=0.0)
    total_hours_after: float | None = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class ProjectReviewAdjustment(TenantScoped, table=True):
    """Per-role hour adjustment trail for an approved review."""

    __tablename__: Any = "project_review_adjustment"
    __table_args__ = (
        UniqueConstraint(
            "review_id", "requirement_id", "role", name="uq_project_review_adjustment_role"
        ),
        Index("ix_project_review_adjustment_review", "review_id", "created_at"),
    )

    id: str = Field(default_factory=lambda: new_id("pradj"), primary_key=True)
    review_id: str = Field(foreign_key="project_review.id", index=True)
    requirement_id: str = Field(index=True)
    requirement_code: str | None = None
    requirement_name: str | None = None
    role: str = Field(index=True)
    before_hours: float = 0.0
    after_hours: float = 0.0
    reason: str = Field(sa_column=Column(Text, nullable=False))
    reviewer_id: str = Field(index=True)
    created_at: datetime = Field(default_factory=utcnow)
