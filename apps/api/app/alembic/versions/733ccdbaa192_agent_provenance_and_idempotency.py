"""agent provenance and idempotency

Revision ID: 733ccdbaa192
Revises: 498263e41c83
Create Date: 2026-11-18 18:19:11.424454
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "733ccdbaa192"
down_revision: str | None = "498263e41c83"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_COL = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.add_column(
        "agent_assembly_candidate",
        sa.Column("template_version_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.create_index(
        op.f("ix_agent_assembly_candidate_template_version_id"),
        "agent_assembly_candidate",
        ["template_version_id"],
    )
    op.create_foreign_key(
        "fk_agent_assembly_candidate_template_version",
        "agent_assembly_candidate",
        "capability_template_version",
        ["template_version_id"],
        ["id"],
    )

    op.add_column(
        "agent_assembly_run",
        sa.Column("idempotency_key", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.create_index(
        op.f("ix_agent_assembly_run_idempotency_key"),
        "agent_assembly_run",
        ["idempotency_key"],
    )
    op.create_index(
        "uq_agent_assembly_run_idempotency",
        "agent_assembly_run",
        ["tenant_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.add_column(
        "project_requirement",
        sa.Column("capability_template_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "project_requirement",
        sa.Column(
            "capability_template_version_id",
            sqlmodel.sql.sqltypes.AutoString(),
            nullable=True,
        ),
    )
    op.add_column(
        "project_requirement",
        sa.Column("module_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "project_requirement",
        sa.Column("assembly_run_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "project_requirement",
        sa.Column("assembly_candidate_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "project_requirement",
        sa.Column(
            "process_refs",
            JSON_COL,
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "project_requirement",
        sa.Column(
            "source",
            sqlmodel.sql.sqltypes.AutoString(),
            nullable=False,
            server_default="manual",
        ),
    )
    op.create_index(
        op.f("ix_project_requirement_assembly_candidate_id"),
        "project_requirement",
        ["assembly_candidate_id"],
    )
    op.create_index(
        op.f("ix_project_requirement_assembly_run_id"),
        "project_requirement",
        ["assembly_run_id"],
    )
    op.create_index(
        op.f("ix_project_requirement_capability_template_id"),
        "project_requirement",
        ["capability_template_id"],
    )
    op.create_index(
        op.f("ix_project_requirement_capability_template_version_id"),
        "project_requirement",
        ["capability_template_version_id"],
    )
    op.create_index(
        op.f("ix_project_requirement_module_id"),
        "project_requirement",
        ["module_id"],
    )
    op.create_index("ix_project_requirement_source", "project_requirement", ["source"])
    op.create_index(
        "ix_project_requirement_template",
        "project_requirement",
        ["capability_template_id", "capability_template_version_id"],
    )
    op.create_foreign_key(
        "fk_project_requirement_assembly_candidate",
        "project_requirement",
        "agent_assembly_candidate",
        ["assembly_candidate_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_project_requirement_module",
        "project_requirement",
        "atom_family",
        ["module_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_project_requirement_assembly_run",
        "project_requirement",
        "agent_assembly_run",
        ["assembly_run_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_project_requirement_template_version",
        "project_requirement",
        "capability_template_version",
        ["capability_template_version_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_project_requirement_template",
        "project_requirement",
        "capability_template",
        ["capability_template_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_project_requirement_template", "project_requirement", type_="foreignkey")
    op.drop_constraint(
        "fk_project_requirement_template_version",
        "project_requirement",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_project_requirement_assembly_run",
        "project_requirement",
        type_="foreignkey",
    )
    op.drop_constraint("fk_project_requirement_module", "project_requirement", type_="foreignkey")
    op.drop_constraint(
        "fk_project_requirement_assembly_candidate",
        "project_requirement",
        type_="foreignkey",
    )
    op.drop_index("ix_project_requirement_template", table_name="project_requirement")
    op.drop_index("ix_project_requirement_source", table_name="project_requirement")
    op.drop_index(op.f("ix_project_requirement_module_id"), table_name="project_requirement")
    op.drop_index(
        op.f("ix_project_requirement_capability_template_version_id"),
        table_name="project_requirement",
    )
    op.drop_index(
        op.f("ix_project_requirement_capability_template_id"),
        table_name="project_requirement",
    )
    op.drop_index(op.f("ix_project_requirement_assembly_run_id"), table_name="project_requirement")
    op.drop_index(
        op.f("ix_project_requirement_assembly_candidate_id"),
        table_name="project_requirement",
    )
    op.drop_column("project_requirement", "source")
    op.drop_column("project_requirement", "process_refs")
    op.drop_column("project_requirement", "assembly_candidate_id")
    op.drop_column("project_requirement", "assembly_run_id")
    op.drop_column("project_requirement", "module_id")
    op.drop_column("project_requirement", "capability_template_version_id")
    op.drop_column("project_requirement", "capability_template_id")

    op.drop_index(
        "uq_agent_assembly_run_idempotency",
        table_name="agent_assembly_run",
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.drop_index(op.f("ix_agent_assembly_run_idempotency_key"), table_name="agent_assembly_run")
    op.drop_column("agent_assembly_run", "idempotency_key")

    op.drop_constraint(
        "fk_agent_assembly_candidate_template_version",
        "agent_assembly_candidate",
        type_="foreignkey",
    )
    op.drop_index(
        op.f("ix_agent_assembly_candidate_template_version_id"),
        table_name="agent_assembly_candidate",
    )
    op.drop_column("agent_assembly_candidate", "template_version_id")
