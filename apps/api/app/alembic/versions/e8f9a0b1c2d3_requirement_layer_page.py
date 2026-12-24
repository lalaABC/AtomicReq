"""requirement implementation layer, page name and backend dependencies

Revision ID: e8f9a0b1c2d3
Revises: b7c8d9e0f1a2
Create Date: 2026-12-05 11:30:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e8f9a0b1c2d3"
down_revision: str | None = "b7c8d9e0f1a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 三个字段都由 AI 产出、人工只做确认与纠偏；旧数据保持 NULL，由前端规则兜底。
    op.execute("ALTER TABLE project_requirement ADD COLUMN IF NOT EXISTS layer VARCHAR")
    op.execute("ALTER TABLE project_requirement ADD COLUMN IF NOT EXISTS page_name VARCHAR")
    op.execute(
        "ALTER TABLE project_requirement ADD COLUMN IF NOT EXISTS "
        "backend_dependencies JSONB NOT NULL DEFAULT '[]'::jsonb"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_project_requirement_layer "
        "ON project_requirement (layer)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_project_requirement_page_name "
        "ON project_requirement (page_name)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_project_requirement_page_name")
    op.execute("DROP INDEX IF EXISTS ix_project_requirement_layer")
    op.execute("ALTER TABLE project_requirement DROP COLUMN IF EXISTS backend_dependencies")
    op.execute("ALTER TABLE project_requirement DROP COLUMN IF EXISTS page_name")
    op.execute("ALTER TABLE project_requirement DROP COLUMN IF EXISTS layer")
