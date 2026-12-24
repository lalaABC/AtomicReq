"""store assistant responses for requirement conversations

Revision ID: c0d1e2f3a4b5
Revises: b9c0d1e2f3a4
Create Date: 2026-11-26 19:10:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c0d1e2f3a4b5"
down_revision: str | None = "b9c0d1e2f3a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE agent_assembly_run ADD COLUMN assistant_text TEXT")
    op.execute(
        "ALTER TABLE agent_assembly_run ADD COLUMN assistant_questions JSONB "
        "NOT NULL DEFAULT '[]'::jsonb"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE agent_assembly_run DROP COLUMN assistant_questions")
    op.execute("ALTER TABLE agent_assembly_run DROP COLUMN assistant_text")
