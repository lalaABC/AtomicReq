"""database hardening: duplicate indexes, version FKs, state checks

Revision ID: e4f5a6b7c8d9
Revises: 733ccdbaa192
Create Date: 2026-11-19 10:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e4f5a6b7c8d9"
down_revision: str | None = "e4f9047f27e0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Duplicate indexes: the model had both an explicit Index() and an
    #    implicit index=True index on the same column.
    op.drop_index("ix_business_process_step_atom", table_name="business_process_step")
    op.drop_index("ix_business_process_step_template", table_name="business_process_step")

    # 2. current_version_id pointers had no foreign keys (verified 0 orphans).
    op.create_foreign_key(
        "fk_capability_template_current_version",
        "capability_template",
        "capability_template_version",
        ["current_version_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_business_rule_current_version",
        "business_rule",
        "business_rule_version",
        ["current_version_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_business_process_current_version",
        "business_process",
        "business_process_version",
        ["current_version_id"],
        ["id"],
    )

    # 3. Missing state-machine checks.
    op.create_check_constraint(
        "ck_atom_family_status",
        "atom_family",
        "status IN ('active','archived')",
    )
    op.create_check_constraint(
        "ck_composition_template_status",
        "composition_template",
        "status IN ('active','archived')",
    )
    op.create_check_constraint(
        "ck_change_request_status",
        "change_request",
        "status IN ('draft','submitted','approved','rejected','effective')",
    )
    op.create_check_constraint(
        "ck_acceptance_criterion_owner_type",
        "acceptance_criterion",
        "owner_type IN ('atom_version','project_requirement')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_acceptance_criterion_owner_type", "acceptance_criterion", type_="check"
    )
    op.drop_constraint("ck_change_request_status", "change_request", type_="check")
    op.drop_constraint(
        "ck_composition_template_status", "composition_template", type_="check"
    )
    op.drop_constraint("ck_atom_family_status", "atom_family", type_="check")

    op.drop_constraint(
        "fk_business_process_current_version", "business_process", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_business_rule_current_version", "business_rule", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_capability_template_current_version",
        "capability_template",
        type_="foreignkey",
    )

    op.create_index(
        "ix_business_process_step_atom",
        "business_process_step",
        ["atom_version_id"],
        unique=False,
    )
    op.create_index(
        "ix_business_process_step_template",
        "business_process_step",
        ["capability_template_id"],
        unique=False,
    )
