"""v2 four-axis fields in atom search

Revision ID: a1b2c3d4e5f6
Revises: 6dc14dc3bfa9
Create Date: 2026-11-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel

from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: str | None = "6dc14dc3bfa9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "atom_search",
        sa.Column("capability", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "atom_search",
        sa.Column("subcapability", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "atom_search",
        sa.Column("industry", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "atom_search",
        sa.Column("requirement_type", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.create_index(op.f("ix_atom_search_capability"), "atom_search", ["capability"], unique=False)
    op.create_index(
        op.f("ix_atom_search_subcapability"),
        "atom_search",
        ["subcapability"],
        unique=False,
    )
    op.create_index(op.f("ix_atom_search_industry"), "atom_search", ["industry"], unique=False)
    op.create_index(
        op.f("ix_atom_search_requirement_type"),
        "atom_search",
        ["requirement_type"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_atom_search_requirement_type"), table_name="atom_search")
    op.drop_index(op.f("ix_atom_search_industry"), table_name="atom_search")
    op.drop_index(op.f("ix_atom_search_subcapability"), table_name="atom_search")
    op.drop_index(op.f("ix_atom_search_capability"), table_name="atom_search")
    op.drop_column("atom_search", "requirement_type")
    op.drop_column("atom_search", "industry")
    op.drop_column("atom_search", "subcapability")
    op.drop_column("atom_search", "capability")
