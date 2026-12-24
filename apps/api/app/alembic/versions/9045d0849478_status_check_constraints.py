"""status check constraints

Revision ID: 9045d0849478
Revises: 39bc60cec5fb
Create Date: 2026-11-17 16:32:49.025110
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op


revision: str = '9045d0849478'
down_revision: str | None = '39bc60cec5fb'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


CHECKS = [
    (
        "ck_atom_status",
        "atom",
        "status IN ('draft','published','deprecated','archived')",
    ),
    (
        "ck_atom_reuse_scope",
        "atom",
        "reuse_scope IN ('generic','industry','customer')",
    ),
    (
        "ck_atom_stability",
        "atom",
        "stability IN ('stable','evolving','experimental')",
    ),
    (
        "ck_atom_complexity",
        "atom",
        "complexity IN ('simple','medium','complex')",
    ),
    (
        "ck_atom_version_status",
        "atom_version",
        "status IN ('draft','review','published','deprecated')",
    ),
    ("ck_baseline_kind", "baseline", "kind IN ('Q','S','D')"),
    (
        "ck_test_case_review_status",
        "test_case",
        "review_status IN ('generated_draft','approved','rejected')",
    ),
    (
        "ck_composition_item_group_type",
        "composition_item",
        "group_type IN ('required','optional','alternative')",
    ),
]


def upgrade() -> None:
    for name, table, condition in CHECKS:
        op.create_check_constraint(name, table, condition)


def downgrade() -> None:
    for name, table, _condition in CHECKS:
        op.drop_constraint(name, table, type_="check")
