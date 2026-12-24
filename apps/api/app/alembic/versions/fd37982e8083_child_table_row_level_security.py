"""child table row level security

Revision ID: fd37982e8083
Revises: 5fefd3e27dfd
Create Date: 2026-11-17 16:56:12.089437
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

from app.core.rls import RLS_CHILD_DISABLE_SQL, RLS_CHILD_ENABLE_SQL


revision: str = 'fd37982e8083'
down_revision: str | None = '5fefd3e27dfd'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for statement in RLS_CHILD_ENABLE_SQL:
        op.execute(statement)


def downgrade() -> None:
    for statement in RLS_CHILD_DISABLE_SQL:
        op.execute(statement)
