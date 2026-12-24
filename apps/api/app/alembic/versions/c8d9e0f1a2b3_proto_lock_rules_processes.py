"""Add prototype manual lock, rule industry_solution target, and process SLA/reject_branch.

Revision ID: c8d9e0f1a2b3
Revises: c7d8e9f0a1b2
Create Date: 2026-12-01 20:12:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8d9e0f1a2b3"
down_revision: str | None = "c7d8e9f0a1b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE prototype ADD COLUMN locked_pages JSONB NOT NULL DEFAULT '[]'::jsonb"
    )
    op.drop_constraint(
        "ck_business_rule_binding_target_type",
        "business_rule_binding",
        type_="check",
    )
    op.create_check_constraint(
        "ck_business_rule_binding_target_type",
        "business_rule_binding",
        "target_type IN ('capability_template','atom','module','process','project','industry_solution')",
    )
    op.add_column("business_process_version", sa.Column("sla_policy", sa.Text(), nullable=True))
    op.add_column("business_process_step", sa.Column("reject_branch", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("business_process_step", "reject_branch")
    op.drop_column("business_process_version", "sla_policy")
    op.drop_constraint(
        "ck_business_rule_binding_target_type",
        "business_rule_binding",
        type_="check",
    )
    op.create_check_constraint(
        "ck_business_rule_binding_target_type",
        "business_rule_binding",
        "target_type IN ('capability_template','atom','module','process','project')",
    )
    op.execute("ALTER TABLE prototype DROP COLUMN locked_pages")
