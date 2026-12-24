"""Track explicit revisions and customer question decisions."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "a719b4c50601"
down_revision = "f3a4b5c6d7e8"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("project", sa.Column("draft_base_version", sa.Integer()))
    op.add_column(
        "agent_assembly_run",
        sa.Column("question_decisions", JSONB(), nullable=False, server_default="{}"),
    )


def downgrade():
    op.drop_column("agent_assembly_run", "question_decisions")
    op.drop_column("project", "draft_base_version")
