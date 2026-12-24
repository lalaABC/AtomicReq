"""one primary capability binding per atom

Revision ID: d2e3f4a5b6c7
Revises: c15b67a58bea
Create Date: 2026-11-18 18:12:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "d2e3f4a5b6c7"
down_revision: str | None = "c15b67a58bea"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        WITH ranked AS (
            SELECT id,
                   row_number() OVER (
                       PARTITION BY atom_id
                       ORDER BY confidence DESC, created_at, id
                   ) AS rn
            FROM atom_capability_binding
            WHERE is_primary AND status <> 'rejected'
        )
        UPDATE atom_capability_binding b
        SET is_primary = false
        FROM ranked r
        WHERE b.id = r.id AND r.rn > 1
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_atom_capability_binding_primary
        ON atom_capability_binding (atom_id)
        WHERE is_primary AND status <> 'rejected'
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_atom_capability_binding_primary")
