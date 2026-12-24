"""reconcile historical review conflicts and store immutable request intent

Revision ID: a8b9c0d1e2f3
Revises: f7a8b9c0d1e2
Create Date: 2026-11-26 17:45:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a8b9c0d1e2f3"
down_revision: str | None = "f7a8b9c0d1e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Preserve the effective request separately from run.intent, which can be
    # enriched by slot supplementation after an idempotent retry.
    op.execute("ALTER TABLE agent_assembly_run ADD COLUMN request_intent JSONB")
    op.execute(
        "UPDATE agent_assembly_run SET request_intent = intent "
        "WHERE request_intent IS NULL"
    )
    op.execute("ALTER TABLE agent_assembly_run ALTER COLUMN request_intent SET NOT NULL")

    # f7 kept only the newest review for duplicate candidates. Reconcile the
    # surviving review with verifiable evidence (a requirement actually linked
    # to the candidate) and the candidate/whole-run state. The audit event keeps
    # the pre-migration decision; f7's archive keeps duplicate decisions for
    # databases that have not passed f7 yet.
    op.execute(
        """
        CREATE TEMP TABLE _review_reconcile ON COMMIT DROP AS
        SELECT
            c.id AS candidate_id,
            c.tenant_id,
            c.run_id,
            c.status AS old_candidate_status,
            r.id AS review_id,
            r.decision AS old_review_decision,
            EXISTS (
                SELECT 1
                FROM project_requirement pr
                WHERE pr.tenant_id = c.tenant_id
                  AND pr.assembly_candidate_id = c.id
            ) AS has_requirement,
            CASE
                WHEN EXISTS (
                    SELECT 1
                    FROM project_requirement pr
                    WHERE pr.tenant_id = c.tenant_id
                      AND pr.assembly_candidate_id = c.id
                ) THEN 'approve'
                WHEN c.status = 'approved' THEN 'reject'
                WHEN r.decision IN ('approve', 'reject') THEN r.decision
                ELSE 'reject'
            END AS effective_decision
        FROM agent_assembly_candidate c
        JOIN agent_assembly_review r
          ON r.candidate_id = c.id
         AND r.tenant_id = c.tenant_id
        """
    )

    op.execute(
        """
        INSERT INTO audit_event (
            id, tenant_id, actor_id, role, at, object_type, object_id, action,
            before, after, reason
        )
        SELECT
            'aud_' || substr(md5(r.candidate_id || r.review_id || clock_timestamp()::text), 1, 24),
            r.tenant_id,
            'system-migration',
            'system',
            now(),
            'agent_assembly_candidate',
            r.candidate_id,
            'review_conflict_resolved',
            jsonb_build_object(
                'review_id', r.review_id,
                'review_decision', r.old_review_decision,
                'candidate_status', r.old_candidate_status,
                'run_id', r.run_id,
                'has_requirement', r.has_requirement
            ),
            jsonb_build_object(
                'review_decision', r.effective_decision,
                'candidate_status',
                CASE WHEN r.effective_decision = 'approve' THEN 'approved' ELSE 'rejected' END
            ),
            'f7 后按可核实入单事实核对冲突；原决定保留在本条审计 before 中；'
            '已在 f7 删除的重复决定无法恢复，需结合 f7 归档或人工核对'
        FROM _review_reconcile r
        WHERE r.old_review_decision IS DISTINCT FROM r.effective_decision
           OR r.old_candidate_status IS DISTINCT FROM
              CASE WHEN r.effective_decision = 'approve' THEN 'approved' ELSE 'rejected' END
        """
    )

    op.execute(
        """
        UPDATE agent_assembly_review r
        SET decision = c.effective_decision
        FROM _review_reconcile c
        WHERE r.id = c.review_id
          AND r.decision IS DISTINCT FROM c.effective_decision
        """
    )
    op.execute(
        """
        UPDATE agent_assembly_candidate c
        SET status = CASE
            WHEN r.effective_decision = 'approve' THEN 'approved'
            ELSE 'rejected'
        END
        FROM _review_reconcile r
        WHERE c.id = r.candidate_id
          AND c.status IS DISTINCT FROM
              CASE WHEN r.effective_decision = 'approve' THEN 'approved' ELSE 'rejected' END
        """
    )
    op.execute(
        """
        UPDATE agent_assembly_run r
        SET status = CASE
            WHEN NOT EXISTS (
                SELECT 1
                FROM agent_assembly_candidate c
                WHERE c.run_id = r.id
                  AND c.status NOT IN ('approved', 'rejected', 'superseded')
            ) THEN
                CASE WHEN EXISTS (
                    SELECT 1
                    FROM agent_assembly_candidate c
                    WHERE c.run_id = r.id AND c.status = 'approved'
                ) THEN 'approved' ELSE 'rejected' END
            WHEN EXISTS (
                SELECT 1
                FROM agent_assembly_candidate c
                WHERE c.run_id = r.id AND c.status = 'review_required'
            ) THEN 'review_required'
            ELSE 'pending_review'
        END
        WHERE EXISTS (
            SELECT 1 FROM agent_assembly_candidate c WHERE c.run_id = r.id
        )
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE agent_assembly_run DROP COLUMN request_intent")
