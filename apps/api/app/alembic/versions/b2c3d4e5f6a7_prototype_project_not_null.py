"""prototype.project_id 加 NOT NULL

Revision ID: b2c3d4e5f6a7
Revises: a3f1c9d2b7e4
Create Date: 2026-12-10 11:00:00.000000

前置条件：库里 prototype.project_id 不能有空值。先跑 scripts/migrate_prototype_layout.py
（--execute 会删掉无项目草稿及其运行、标注），预演报告里「alembic 加 NOT NULL 的
前置条件」显示「满足」再升级；否则本迁移会被数据库拒绝。
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b2c3d4e5f6a7"
down_revision: str | None = "a3f1c9d2b7e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "prototype",
        "project_id",
        existing_type=sa.String(),
        existing_nullable=True,
        nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "prototype",
        "project_id",
        existing_type=sa.String(),
        existing_nullable=False,
        nullable=True,
    )
