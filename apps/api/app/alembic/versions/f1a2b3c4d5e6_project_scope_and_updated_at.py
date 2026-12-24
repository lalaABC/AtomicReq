"""project data scope: department, members and project updated_at

Revision ID: f1a2b3c4d5e6
Revises: e4f5a6b7c8d9
Create Date: 2026-11-26 15:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from app.core.rls import _disable_statements, _enable_statements

from alembic import op

revision: str = "f1a2b3c4d5e6"
down_revision: str | None = "e4f5a6b7c8d9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("app_user", sa.Column("department", sa.String(128), nullable=True))
    op.create_index("ix_app_user_department", "app_user", ["department"])

    op.add_column("project", sa.Column("department", sa.String(128), nullable=True))
    op.create_index("ix_project_department", "project", ["department"])
    op.add_column(
        "project",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # Existing projects never had a project-level update time; use their own
    # creation/requirement activity instead of the migration timestamp.
    op.execute(
        """
        UPDATE project p
        SET updated_at = GREATEST(
            p.created_at,
            COALESCE(
                (SELECT MAX(r.updated_at) FROM project_requirement r WHERE r.project_id = p.id),
                p.created_at
            )
        )
        """
    )

    op.create_table(
        "project_member",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenant.id"), nullable=False),
        sa.Column("project_id", sa.String(), sa.ForeignKey("project.id"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("app_user.id"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("project_id", "user_id", name="uq_project_member_project_user"),
    )
    op.create_index("ix_project_member_tenant_id", "project_member", ["tenant_id"])
    op.create_index("ix_project_member_project_id", "project_member", ["project_id"])
    op.create_index("ix_project_member_user_id", "project_member", ["user_id"])
    for statement in _enable_statements("project_member"):
        op.execute(statement)


def downgrade() -> None:
    for statement in reversed(_disable_statements("project_member")):
        op.execute(statement)
    op.drop_index("ix_project_member_user_id", table_name="project_member")
    op.drop_index("ix_project_member_project_id", table_name="project_member")
    op.drop_index("ix_project_member_tenant_id", table_name="project_member")
    op.drop_table("project_member")
    op.drop_column("project", "updated_at")
    op.drop_index("ix_project_department", table_name="project")
    op.drop_column("project", "department")
    op.drop_index("ix_app_user_department", table_name="app_user")
    op.drop_column("app_user", "department")
