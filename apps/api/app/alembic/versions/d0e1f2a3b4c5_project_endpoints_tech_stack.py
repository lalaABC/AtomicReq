"""Add endpoints and tech_stack JSONB columns to project table.

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
Create Date: 2026-12-02 19:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d0e1f2a3b4c5"
down_revision = "c9d0e1f2a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
    op.add_column(
        "project",
        sa.Column("endpoints", json_type, nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column(
        "project",
        sa.Column("tech_stack", json_type, nullable=False, server_default=sa.text("'[]'")),
    )


def downgrade() -> None:
    op.drop_column("project", "tech_stack")
    op.drop_column("project", "endpoints")
