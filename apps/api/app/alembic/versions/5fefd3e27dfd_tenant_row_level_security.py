"""tenant row level security

Revision ID: 5fefd3e27dfd
Revises: fc069d942406
Create Date: 2026-11-17 16:54:40.832160
"""

from collections.abc import Sequence

from alembic import op
from sqlalchemy import inspect

from app.core.rls import TENANT_TABLES, _disable_statements, _enable_statements


revision: str = '5fefd3e27dfd'
down_revision: str | None = 'fc069d942406'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 本版本早于部分表的创建（business_process、capability_template、prototype 等），
    # 逐表检查存在性；尚不存在的表由创建它的迁移自己启用 RLS。
    existing = set(inspect(op.get_bind()).get_table_names())
    for table in TENANT_TABLES:
        if table not in existing:
            continue
        for statement in _enable_statements(table):
            op.execute(statement)


def downgrade() -> None:
    existing = set(inspect(op.get_bind()).get_table_names())
    for table in reversed(TENANT_TABLES):
        if table not in existing:
            continue
        for statement in _disable_statements(table):
            op.execute(statement)
