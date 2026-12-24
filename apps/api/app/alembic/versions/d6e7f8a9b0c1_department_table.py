"""Add tenant-scoped department table managed by admins.

Revision ID: d6e7f8a9b0c1
Revises: c5d6e7f8a9b0
Create Date: 2026-12-17 11:25:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "d6e7f8a9b0c1"
down_revision = "c5d6e7f8a9b0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("department"):
        op.create_table(
            "department",
            sa.Column("tenant_id", sa.String(), nullable=False),
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("tenant_id", "name", name="uq_department_tenant_name"),
        )
        op.create_index("ix_department_tenant_id", "department", ["tenant_id"], unique=False)
        op.create_index("ix_department_name", "department", ["name"], unique=False)
        op.create_index(
            "ix_department_tenant_name", "department", ["tenant_id", "name"], unique=False
        )

    # 回填历史成员和项目中已经存在的部门名称，保证升级平滑。
    op.execute(
        sa.text(
            """
            INSERT INTO department (id, tenant_id, name, description, created_at, updated_at)
            SELECT
                'dep_' || substr(md5(src.tenant_id || ':' || src.dept_name), 1, 24),
                src.tenant_id,
                src.dept_name,
                NULL,
                NOW(),
                NOW()
            FROM (
                SELECT DISTINCT tenant_id, btrim(department) AS dept_name
                FROM app_user
                WHERE department IS NOT NULL AND btrim(department) <> ''
                UNION
                SELECT DISTINCT tenant_id, btrim(department) AS dept_name
                FROM project
                WHERE department IS NOT NULL AND btrim(department) <> ''
            ) AS src
            ON CONFLICT (tenant_id, name) DO NOTHING
            """
        )
    )

    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE department ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE department FORCE ROW LEVEL SECURITY")
        op.execute("DROP POLICY IF EXISTS tenant_isolation ON department")
        op.execute(
            "CREATE POLICY tenant_isolation ON department "
            "USING (tenant_id = current_setting('app.tenant_id', true)) "
            "WITH CHECK (tenant_id = current_setting('app.tenant_id', true))"
        )


def downgrade() -> None:
    op.drop_index("ix_department_tenant_name", table_name="department")
    op.drop_index("ix_department_name", table_name="department")
    op.drop_index("ix_department_tenant_id", table_name="department")
    op.drop_table("department")
