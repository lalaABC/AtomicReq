"""project creator identity and activity backfill

Revision ID: a2b3c4d5e6f7
Revises: f1a2b3c4d5e6
Create Date: 2026-11-26 15:50:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a2b3c4d5e6f7"
down_revision: str | None = "f1a2b3c4d5e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("project", sa.Column("created_by", sa.String(), nullable=True))
    op.create_index("ix_project_created_by", "project", ["created_by"])

    # Preserve the original creator when the owner was transferred later.
    # The project "created" audit is the only trustworthy source for legacy rows;
    # fall back to the current owner when no such audit exists.
    op.execute(
        """
        UPDATE project p
        SET created_by = COALESCE(
            (
                SELECT ae.actor_id
                FROM audit_event ae
                WHERE ae.tenant_id = p.tenant_id
                  AND ae.object_type = 'project'
                  AND ae.object_id = p.id
                  AND ae.action = 'created'
                ORDER BY ae.at ASC
                LIMIT 1
            ),
            p.owner_id
        )
        """
    )

    # Latest real activity was project metadata updates, requirement changes or
    # creation. Do not keep the migration timestamp from the previous backfill.
    op.execute(
        """
        UPDATE project p
        SET updated_at = GREATEST(
            p.created_at,
            COALESCE(
                (
                    SELECT MAX(ae.at)
                    FROM audit_event ae
                    WHERE ae.tenant_id = p.tenant_id
                      AND ae.object_type = 'project'
                      AND ae.object_id = p.id
                ),
                p.created_at
            ),
            COALESCE(
                (
                    SELECT MAX(r.updated_at)
                    FROM project_requirement r
                    WHERE r.tenant_id = p.tenant_id
                      AND r.project_id = p.id
                ),
                p.created_at
            )
        )
        """
    )


def downgrade() -> None:
    op.drop_index("ix_project_created_by", table_name="project")
    op.drop_column("project", "created_by")
