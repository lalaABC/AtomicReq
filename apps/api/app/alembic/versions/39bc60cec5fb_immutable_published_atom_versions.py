"""immutable published atom versions

Revision ID: 39bc60cec5fb
Revises: 9ee35ed91d3d
Create Date: 2026-11-17 16:11:17.402830
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

from app.core.db_guards import ATOM_VERSION_GUARD_DROP_SQL, ATOM_VERSION_GUARD_SQL


revision: str = '39bc60cec5fb'
down_revision: str | None = '9ee35ed91d3d'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for statement in ATOM_VERSION_GUARD_SQL:
        op.execute(statement)


def downgrade() -> None:
    for statement in ATOM_VERSION_GUARD_DROP_SQL:
        op.execute(statement)
