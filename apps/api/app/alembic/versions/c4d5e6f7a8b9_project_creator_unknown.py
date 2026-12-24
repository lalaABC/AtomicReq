"""do not treat the current owner as the historical creator

Revision ID: c4d5e6f7a8b9
Revises: b3c4d5e6f7a8
Create Date: 2026-11-26 16:10:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c4d5e6f7a8b9"
down_revision: str | None = "b3c4d5e6f7a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Re-sync from a trustworthy "created" audit first.
    op.execute(
        """
        UPDATE project p
        SET created_by = (
            SELECT ae.actor_id
            FROM audit_event ae
            WHERE ae.tenant_id = p.tenant_id
              AND ae.object_type = 'project'
              AND ae.object_id = p.id
              AND ae.action = 'created'
            ORDER BY ae.at ASC
            LIMIT 1
        )
        WHERE EXISTS (
            SELECT 1
            FROM audit_event ae
            WHERE ae.tenant_id = p.tenant_id
              AND ae.object_type = 'project'
              AND ae.object_id = p.id
              AND ae.action = 'created'
        )
        """
    )

    # The previous backfill fell back to owner_id when no "created" audit
    # existed. That permanently mislabels a transferred owner as the creator.
    # With no trustworthy creation audit the creator is unknown: keep NULL
    # and let the independent owner/member rules decide today's access.
    op.execute(
        """
        UPDATE project p
        SET created_by = NULL
        WHERE p.created_by IS NOT NULL
          AND NOT EXISTS (
              SELECT 1
              FROM audit_event ae
              WHERE ae.tenant_id = p.tenant_id
                AND ae.object_type = 'project'
                AND ae.object_id = p.id
                AND ae.action = 'created'
          )
        """
    )


def downgrade() -> None:
    # Cannot reconstruct whose owner fallback was applied; keep identities
    # unknown rather than restoring a misleading value.
    pass
