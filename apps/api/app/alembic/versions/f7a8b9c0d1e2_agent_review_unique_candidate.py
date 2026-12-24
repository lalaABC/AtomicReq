"""one review record per assembly candidate

Revision ID: f7a8b9c0d1e2
Revises: e6f7a8b9c0d1
Create Date: 2026-11-26 17:20:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f7a8b9c0d1e2"
down_revision: str | None = "e6f7a8b9c0d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Preserve every decision of a candidate that has duplicate reviews before
    # removing duplicates. The audit event is the traceable conflict record.
    op.execute(
        """
        INSERT INTO audit_event (
            id, tenant_id, actor_id, role, at, object_type, object_id, action,
            before, after, reason
        )
        SELECT
            'aud_' || substr(md5(r.id || clock_timestamp()::text), 1, 24),
            r.tenant_id,
            'system-migration',
            'system',
            now(),
            'agent_assembly_candidate',
            r.candidate_id,
            'review_conflict_archived',
            jsonb_build_object(
                'review_id', r.id,
                'decision', r.decision,
                'reviewer_id', r.reviewer_id,
                'note', r.note,
                'review_created_at', r.created_at,
                'before', r.before,
                'after', r.after
            ),
            NULL,
            'f7 唯一化前归档重复审核决定，保留历史证据'
        FROM agent_assembly_review r
        JOIN (
            SELECT candidate_id
            FROM agent_assembly_review
            GROUP BY candidate_id
            HAVING count(*) > 1
        ) d ON d.candidate_id = r.candidate_id
        """
    )

    # Keep the newest review for each candidate before enforcing the invariant.
    op.execute(
        """
        DELETE FROM agent_assembly_review a
        USING agent_assembly_review b
        WHERE a.candidate_id = b.candidate_id
          AND (a.created_at, a.id) < (b.created_at, b.id)
        """
    )
    op.create_unique_constraint(
        "uq_agent_assembly_review_candidate",
        "agent_assembly_review",
        ["candidate_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_agent_assembly_review_candidate",
        "agent_assembly_review",
        type_="unique",
    )
