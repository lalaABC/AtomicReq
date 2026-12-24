"""forward-fix departments after the original d5 was deployed

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-11-26 16:40:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e6f7a8b9c0d1"
down_revision: str | None = "d5e6f7a8b9c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The first d5 deployment lacked human-NULL, tenant-scoped evidence and
    # replay-stable decisions. This forward migration applies the corrected
    # resolution to databases that already recorded d5 as applied.
    # - keep an explicitly assigned department (audited before/after change);
    # - keep departments of projects whose creator is backed by a created audit;
    # - for unknown creators, keep a department only when it equals the current
    #   owner's department; otherwise clear it and file an audit record;
    # - fill still-empty departments from the current owner or trusted creator.
    op.execute(
        """
        CREATE TEMP TABLE _project_dept_resolution_forward ON COMMIT DROP AS
        WITH human AS (
            SELECT DISTINCT ON (ae.tenant_id, ae.object_id)
                ae.tenant_id,
                ae.object_id,
                ae.after->>'department' AS decided_department
            FROM audit_event ae
            JOIN project p
              ON p.id = ae.object_id
             AND p.tenant_id = ae.tenant_id
            WHERE ae.object_type = 'project'
              AND ae.action = 'updated'
              AND (ae.before->>'department') IS DISTINCT FROM (ae.after->>'department')
            ORDER BY ae.tenant_id, ae.object_id, ae.at DESC, ae.id DESC
        ),
        migration AS (
            SELECT DISTINCT ON (ae.tenant_id, ae.object_id)
                ae.tenant_id,
                ae.object_id,
                ae.after->>'department' AS decided_department
            FROM audit_event ae
            JOIN project p
              ON p.id = ae.object_id
             AND p.tenant_id = ae.tenant_id
            WHERE ae.object_type = 'project'
              AND ae.action = 'department_reassigned'
            ORDER BY ae.tenant_id, ae.object_id, ae.at DESC, ae.id DESC
        )
        SELECT
            p.id,
            p.tenant_id,
            p.department AS old_department,
            CASE
                -- A human decision wins over every migration inference,
                -- including an explicit clear to NULL.
                WHEN human.object_id IS NOT NULL THEN human.decided_department
                -- Replaying the same migration must reuse its prior decision.
                WHEN migration.object_id IS NOT NULL THEN migration.decided_department
                WHEN p.created_by IS NOT NULL THEN
                    COALESCE(p.department, owner.department, creator.department)
                WHEN p.department IS NOT NULL
                     AND owner.department IS NOT DISTINCT FROM p.department THEN
                    p.department
                WHEN p.department IS NOT NULL THEN
                    NULL
                ELSE
                    owner.department
            END AS new_department
        FROM project p
        LEFT JOIN human
               ON human.tenant_id = p.tenant_id
              AND human.object_id = p.id
        LEFT JOIN migration
               ON migration.tenant_id = p.tenant_id
              AND migration.object_id = p.id
        LEFT JOIN app_user owner
               ON owner.id = p.owner_id
              AND owner.tenant_id = p.tenant_id
        LEFT JOIN app_user creator
               ON creator.id = p.created_by
              AND creator.tenant_id = p.tenant_id
        """
    )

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
            'project',
            r.id,
            'department_reassigned',
            jsonb_build_object('department', r.old_department),
            jsonb_build_object(
                'department', r.new_department,
                'source', 'migration_recompute'
            ),
            '历史部门归属重算：保留显式分配与可信负责人/创建人部门，清除旧 created_by 推断'
        FROM _project_dept_resolution_forward r
        WHERE r.old_department IS DISTINCT FROM r.new_department
        """
    )

    op.execute(
        """
        UPDATE project p
        SET department = r.new_department
        FROM _project_dept_resolution_forward r
        WHERE p.id = r.id
          AND p.department IS DISTINCT FROM r.new_department
        """
    )


def downgrade() -> None:
    # The previous inferred values cannot be reconstructed reliably. The
    # audit_event rows written by this migration remain the review record.
    pass
