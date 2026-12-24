from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Column, Index, Text, UniqueConstraint, text
from sqlmodel import Field

from app.models.base import TenantScoped, json_col, new_id, utcnow


class AgentAssemblyRun(TenantScoped, table=True):
    """One Agent assembly attempt for a project/context."""

    __tablename__: Any = "agent_assembly_run"
    __table_args__ = (
        Index("ix_agent_assembly_run_project_status", "project_id", "status"),
        Index(
            "uq_agent_assembly_run_idempotency",
            "tenant_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        CheckConstraint(
            "status IN ('parsing','proposing','review_required','pending_review',"
            "'approved','rejected','failed')",
            name="ck_agent_assembly_run_status",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("arun"), primary_key=True)
    project_id: str | None = Field(default=None, foreign_key="project.id", index=True)
    actor_id: str = Field(default="agent", index=True)
    idempotency_key: str | None = Field(default=None, index=True)
    input_text: str = Field(default="", sa_column=Column(Text))
    intent: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    request_intent: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    request_intent_known: bool = Field(default=True, index=True)
    assistant_text: str | None = Field(default=None, sa_column=Column(Text))
    assistant_flows: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    question_decisions: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    assistant_questions: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    status: str = Field(default="proposing", index=True)
    model: str | None = None
    prompt_version: str | None = None
    error: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class AgentAssemblyCandidate(TenantScoped, table=True):
    """A proposed capability/template/atom combination awaiting human review."""

    __tablename__: Any = "agent_assembly_candidate"
    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "template_id",
            "atom_version_id",
            "object_type",
            name="uq_agent_assembly_candidate_key",
        ),
        Index("ix_agent_assembly_candidate_run_status", "run_id", "status"),
        Index("ix_agent_assembly_candidate_tenant_status", "tenant_id", "status"),
        CheckConstraint(
            "status IN ('pending_review','review_required','approved','rejected','superseded')",
            name="ck_agent_assembly_candidate_status",
        ),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_agent_assembly_candidate_confidence",
        ),
    )

    id: str = Field(default_factory=lambda: new_id("acand"), primary_key=True)
    run_id: str = Field(foreign_key="agent_assembly_run.id", index=True)
    template_id: str = Field(foreign_key="capability_template.id", index=True)
    template_version_id: str | None = Field(
        default=None, foreign_key="capability_template_version.id", index=True
    )
    template_version: str = Field(default="1.0.0")
    atom_id: str | None = Field(default=None, foreign_key="atom.id", index=True)
    atom_version_id: str | None = Field(default=None, foreign_key="atom_version.id", index=True)
    module_id: str | None = Field(default=None, foreign_key="atom_family.id", index=True)
    object_type: str = Field(default="", index=True)
    object_label: str | None = None
    proposed_config: dict = Field(
        default_factory=dict, sa_column=json_col(nullable=False, default=dict)
    )
    rule_refs: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    process_refs: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    missing_slots: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    reasons: list = Field(default_factory=list, sa_column=json_col(nullable=False, default=list))
    alternatives: list = Field(
        default_factory=list, sa_column=json_col(nullable=False, default=list)
    )
    confidence: float = Field(default=0.5)
    score: float = Field(default=0.0)
    status: str = Field(default="pending_review", index=True)
    review_note: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class AgentAssemblyReview(TenantScoped, table=True):
    __tablename__: Any = "agent_assembly_review"
    __table_args__ = (
        Index("ix_agent_assembly_review_candidate", "candidate_id", "created_at"),
        UniqueConstraint("candidate_id", name="uq_agent_assembly_review_candidate"),
    )

    id: str = Field(default_factory=lambda: new_id("arev"), primary_key=True)
    candidate_id: str = Field(foreign_key="agent_assembly_candidate.id", index=True)
    reviewer_id: str = Field(index=True)
    decision: str = Field(index=True)  # approve / reject / edit
    note: str | None = Field(default=None, sa_column=Column(Text))
    before: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    after: dict = Field(default_factory=dict, sa_column=json_col(nullable=False, default=dict))
    created_at: datetime = Field(default_factory=utcnow)
