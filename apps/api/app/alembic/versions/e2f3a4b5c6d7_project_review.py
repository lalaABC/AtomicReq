"""project review lock snapshots and hour adjustment trail

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-11-27 12:20:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e2f3a4b5c6d7"
down_revision: str | None = "d1e2f3a4b5c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE project_review (
            id VARCHAR PRIMARY KEY,
            tenant_id VARCHAR NOT NULL REFERENCES tenant(id),
            project_id VARCHAR NOT NULL REFERENCES project(id),
            baseline_id VARCHAR NOT NULL REFERENCES baseline(id),
            version INTEGER NOT NULL DEFAULT 1,
            status VARCHAR NOT NULL DEFAULT 'submitted',
            submitted_by VARCHAR,
            submitted_at TIMESTAMP,
            reviewed_by VARCHAR,
            reviewed_at TIMESTAMP,
            comment TEXT,
            baseline_hash VARCHAR NOT NULL,
            approved_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
            approved_hash VARCHAR,
            total_hours_before DOUBLE PRECISION NOT NULL DEFAULT 0,
            total_hours_after DOUBLE PRECISION,
            created_at TIMESTAMP NOT NULL,
            updated_at TIMESTAMP NOT NULL,
            CONSTRAINT ck_project_review_status
                CHECK (status IN ('submitted','approved','rejected')),
            CONSTRAINT uq_project_review_version UNIQUE (project_id, version),
            CONSTRAINT uq_project_review_baseline UNIQUE (baseline_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_project_review_project_status ON project_review(project_id, status)"
    )
    op.execute("CREATE INDEX ix_project_review_tenant ON project_review(tenant_id)")
    op.execute(
        "CREATE UNIQUE INDEX uq_project_review_one_submitted "
        "ON project_review(project_id) WHERE status = 'submitted'"
    )
    op.execute("CREATE INDEX ix_project_review_baseline_hash ON project_review(baseline_hash)")
    op.execute(
        """
        CREATE TABLE project_review_adjustment (
            id VARCHAR PRIMARY KEY,
            tenant_id VARCHAR NOT NULL REFERENCES tenant(id),
            review_id VARCHAR NOT NULL REFERENCES project_review(id),
            requirement_id VARCHAR NOT NULL,
            requirement_code VARCHAR,
            requirement_name VARCHAR,
            role VARCHAR NOT NULL,
            before_hours DOUBLE PRECISION NOT NULL DEFAULT 0,
            after_hours DOUBLE PRECISION NOT NULL DEFAULT 0,
            reason TEXT NOT NULL,
            reviewer_id VARCHAR NOT NULL,
            created_at TIMESTAMP NOT NULL,
            CONSTRAINT uq_project_review_adjustment_role
                UNIQUE (review_id, requirement_id, role)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_project_review_adjustment_review "
        "ON project_review_adjustment(review_id, created_at)"
    )
    op.execute(
        "CREATE INDEX ix_project_review_adjustment_tenant ON project_review_adjustment(tenant_id)"
    )
    # Historical D baselines are already locked snapshots; expose them as approved reviews.
    op.execute(
        """
        INSERT INTO project_review (
            id, tenant_id, project_id, baseline_id, version, status,
            submitted_by, submitted_at, reviewed_by, reviewed_at, comment,
            baseline_hash, approved_snapshot, approved_hash,
            total_hours_before, total_hours_after, created_at, updated_at
        )
        SELECT
            'prev_mig_' || substr(md5(b.id), 1, 12),
            b.tenant_id, b.project_id, b.id,
            row_number() OVER (PARTITION BY b.project_id ORDER BY b.created_at, b.id),
            'approved',
            COALESCE(b.approved_by, 'migration'),
            COALESCE(b.approved_at, b.created_at),
            COALESCE(b.approved_by, 'migration'),
            COALESCE(b.approved_at, b.created_at),
            '历史 D 版快照迁移',
            b.content_hash, b.snapshot, b.content_hash,
            COALESCE((b.snapshot->>'total_hours')::double precision, 0),
            COALESCE((b.snapshot->>'total_hours')::double precision, 0),
            b.created_at, COALESCE(b.approved_at, b.created_at)
        FROM baseline b
        WHERE b.kind = 'D'
        ON CONFLICT (baseline_id) DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE project_review_adjustment")
    op.execute("DROP TABLE project_review")
