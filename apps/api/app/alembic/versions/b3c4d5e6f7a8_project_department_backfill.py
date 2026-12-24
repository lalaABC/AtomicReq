"""project department backfill for legacy rows

Revision ID: b3c4d5e6f7a8
Revises: a2b3c4d5e6f7
Create Date: 2026-11-26 16:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b3c4d5e6f7a8"
down_revision: str | None = "a2b3c4d5e6f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Legacy projects were created before department existed. Use the current
    # owner's department, then the creator's department only when a trusted
    # "created" audit proves that created_by really is the creator.
    op.execute(
        """
        UPDATE project p
        SET department = candidate.department
        FROM (
            SELECT p2.id,
                   COALESCE(
                       owner.department,
                       CASE
                           WHEN EXISTS (
                               SELECT 1
                               FROM audit_event ae
                               WHERE ae.tenant_id = p2.tenant_id
                                 AND ae.object_type = 'project'
                                 AND ae.object_id = p2.id
                                 AND ae.action = 'created'
                                 AND ae.actor_id = p2.created_by
                           )
                           THEN creator.department
                       END
                   ) AS department
            FROM project p2
            LEFT JOIN app_user owner
                   ON owner.id = p2.owner_id
                  AND owner.tenant_id = p2.tenant_id
            LEFT JOIN app_user creator
                   ON creator.id = p2.created_by
                  AND creator.tenant_id = p2.tenant_id
            WHERE p2.department IS NULL
              AND NOT EXISTS (
                  SELECT 1
                  FROM audit_event ae
                  WHERE ae.tenant_id = p2.tenant_id
                    AND ae.object_type = 'project'
                    AND ae.object_id = p2.id
                    AND ae.action = 'updated'
                    AND (ae.before->>'department') IS DISTINCT FROM (ae.after->>'department')
              )
        ) candidate
        WHERE p.id = candidate.id
          AND candidate.department IS NOT NULL
        """
    )


def downgrade() -> None:
    # Data backfill only; dropping the inferred department would destroy data.
    pass
