"""require verifiable approval credentials for historical D baselines

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
Create Date: 2026-11-27 13:05:00.000000

The previous e2 backfill marked every D baseline as approved. That was too
permissive: a locked snapshot alone is not proof that a reviewer/admin
approved it. This forward migration reclassifies those rows in place:

- trusted: baseline has approved_by + approved_at, that user is an active
  reviewer/admin in the same tenant, and a published/approved baseline audit
  event exists for that exact user and baseline;
- untrusted/partial: keep the baseline snapshot, clear fabricated reviewer
  fields and approved hash, and mark the review pending_approval for a real
  authorized approval.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f3a4b5c6d7e8"
down_revision: str | None = "e2f3a4b5c6d7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TRUSTED_SQL = """
    b.approved_by IS NOT NULL
    AND b.approved_at IS NOT NULL
    AND b.tenant_id = r.tenant_id
    AND b.project_id = r.project_id
    AND EXISTS (
        SELECT 1 FROM app_user u
        WHERE u.id = b.approved_by
          AND u.tenant_id = b.tenant_id
          AND u.is_active = true
          AND u.role IN ('reviewer', 'admin')
    )
    AND EXISTS (
        SELECT 1 FROM audit_event a
        WHERE a.tenant_id = b.tenant_id
          AND a.object_type = 'baseline'
          AND a.object_id = b.id
          AND a.actor_id = b.approved_by
          AND a.action IN ('published', 'approved')
    )
"""


def upgrade() -> None:
    # Existing installations already ran e2; widen the status check idempotently.
    op.execute("ALTER TABLE project_review DROP CONSTRAINT IF EXISTS ck_project_review_status")
    op.execute(
        "ALTER TABLE project_review ADD CONSTRAINT ck_project_review_status "
        "CHECK (status IN ('pending_approval','submitted','approved','rejected'))"
    )

    # Real historical approvals: preserve them and restore the actual reviewer.
    op.execute(
        f"""
        UPDATE project_review AS r
        SET status = 'approved',
            submitted_by = COALESCE(b.approved_by, r.submitted_by),
            submitted_at = COALESCE(b.approved_at, r.submitted_at),
            reviewed_by = b.approved_by,
            reviewed_at = b.approved_at,
            comment = '历史 D 版快照：审批凭据已核验',
            baseline_hash = b.content_hash,
            approved_snapshot = b.snapshot,
            approved_hash = b.content_hash,
            total_hours_before = COALESCE((b.snapshot->>'total_hours')::double precision, 0),
            total_hours_after = COALESCE((b.snapshot->>'total_hours')::double precision, 0),
            updated_at = COALESCE(b.approved_at, r.updated_at)
        FROM baseline AS b
        WHERE b.id = r.baseline_id
          AND r.comment = '历史 D 版快照迁移'
          AND {TRUSTED_SQL}
        """
    )

    # Missing/partial/unverifiable credentials: never fabricate a reviewer.
    # The baseline snapshot itself remains untouched for later formal approval.
    op.execute(
        f"""
        UPDATE project_review AS r
        SET status = 'pending_approval',
            submitted_by = 'migration',
            submitted_at = r.created_at,
            reviewed_by = NULL,
            reviewed_at = NULL,
            comment = '历史锁版：缺少可核实审批凭据，待授权人员核准',
            approved_snapshot = '{{}}'::jsonb,
            approved_hash = NULL,
            total_hours_after = NULL,
            updated_at = r.created_at
        FROM baseline AS b
        WHERE b.id = r.baseline_id
          AND r.comment = '历史 D 版快照迁移'
          AND NOT ({TRUSTED_SQL})
        """
    )


def downgrade() -> None:
    # Data reclassification is intentionally not guessed backwards. Only the
    # status check is narrowed after forced pending rows are made explicit.
    op.execute(
        "UPDATE project_review SET status = 'submitted', "
        "comment = '历史锁版：迁移降级回送审' WHERE status = 'pending_approval'"
    )
    op.execute("ALTER TABLE project_review DROP CONSTRAINT IF EXISTS ck_project_review_status")
    op.execute(
        "ALTER TABLE project_review ADD CONSTRAINT ck_project_review_status "
        "CHECK (status IN ('submitted','approved','rejected'))"
    )
