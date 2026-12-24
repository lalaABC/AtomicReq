from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, Index, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.models.base import TenantScoped, json_col, new_id, utcnow


class AcceptanceCriterion(SQLModel, table=True):
    """Given/When/Then criterion attached to an atom version or a project requirement."""

    __tablename__: Any = "acceptance_criterion"
    __table_args__ = (
        Index("ix_acceptance_criterion_owner", "owner_type", "owner_id"),
        UniqueConstraint("owner_type", "owner_id", "seq", name="uq_acceptance_owner_seq"),
        CheckConstraint(
            "owner_type IN ('atom_version','project_requirement')",
            name="ck_acceptance_criterion_owner_type",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("ac"), primary_key=True)
    owner_type: str = Field(index=True)  # atom_version / project_requirement
    owner_id: str = Field(index=True)
    seq: int = Field(default=1)
    scenario: str
    given: str | None = Field(default=None, sa_column=Column(Text))
    when: str | None = Field(default=None, sa_column=Column(Text))
    then: str | None = Field(default=None, sa_column=Column(Text))
    variant_condition: str | None = Field(default=None, sa_column=Column(Text))
    category: str = Field(default="main", index=True)  # main/exception/boundary/permission/nfr
    created_at: datetime = Field(default_factory=utcnow)


class TestCase(TenantScoped, table=True):
    __tablename__: Any = "test_case"
    __table_args__ = (
        Index("ix_test_case_project_review", "project_id", "review_status"),
        UniqueConstraint("tenant_id", "code", name="uq_test_case_tenant_code"),
        CheckConstraint(
            "review_status IN ('generated_draft','approved','rejected')",
            name="ck_test_case_review_status",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("tc"), primary_key=True)
    code: str = Field(index=True)
    project_id: str | None = Field(default=None, foreign_key="project.id", index=True)
    title: str
    preconditions: str | None = Field(default=None, sa_column=Column(Text))
    steps: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    expected: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    category: str = Field(default="functional", index=True)
    priority: str = Field(default="P1", index=True)
    test_data: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    review_status: str = Field(default="generated_draft", index=True)
    generated_by: str = Field(default="system")
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class TestCaseTrace(SQLModel, table=True):
    __tablename__: Any = "test_case_trace"
    __table_args__ = (
        Index(
            "uq_test_case_trace_edge",
            "test_case_id",
            "criterion_id",
            "requirement_id",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: str = Field(default_factory=lambda: new_id("tct"), primary_key=True)
    test_case_id: str = Field(foreign_key="test_case.id", index=True)
    criterion_id: str | None = Field(
        default=None, foreign_key="acceptance_criterion.id", index=True
    )
    requirement_id: str | None = Field(
        default=None, foreign_key="project_requirement.id", index=True
    )
    coverage_type: str = Field(default="criterion", index=True)
    created_at: datetime = Field(default_factory=utcnow)
