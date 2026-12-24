"""mark historical request intent evidence as unknown

Revision ID: b9c0d1e2f3a4
Revises: a8b9c0d1e2f3
Create Date: 2026-11-26 17:58:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b9c0d1e2f3a4"
down_revision: str | None = "a8b9c0d1e2f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # a8 backfilled request_intent from run.intent. For runs supplemented by
    # the pre-a8 API, run.intent had already been enriched, so that backfill is
    # not proof of the original request. Mark all pre-existing rows unknown and
    # let only future rows assert exact intent evidence.
    op.execute("ALTER TABLE agent_assembly_run ADD COLUMN request_intent_known BOOLEAN")
    op.execute("UPDATE agent_assembly_run SET request_intent_known = false")
    op.execute("ALTER TABLE agent_assembly_run ALTER COLUMN request_intent_known SET DEFAULT true")
    op.execute("ALTER TABLE agent_assembly_run ALTER COLUMN request_intent_known SET NOT NULL")
    op.execute(
        "CREATE INDEX ix_agent_assembly_run_request_intent_known "
        "ON agent_assembly_run (request_intent_known)"
    )


def downgrade() -> None:
    op.execute(
        "DROP INDEX IF EXISTS ix_agent_assembly_run_request_intent_known"
    )
    op.execute("ALTER TABLE agent_assembly_run DROP COLUMN request_intent_known")
