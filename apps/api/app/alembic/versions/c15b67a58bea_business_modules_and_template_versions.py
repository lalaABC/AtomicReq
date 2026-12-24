"""business modules and template versions

Revision ID: c15b67a58bea
Revises: a1b18c1f1fe3
Create Date: 2026-11-18 18:05:04.165000
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c15b67a58bea"
down_revision: str | None = "a1b18c1f1fe3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_COL = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "capability_template_version",
        sa.Column("tenant_id", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("id", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("template_id", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("semver", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("status", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("object_schema", JSON_COL, nullable=False),
        sa.Column("role_schema", JSON_COL, nullable=False),
        sa.Column("terminal_schema", JSON_COL, nullable=False),
        sa.Column("config_schema", JSON_COL, nullable=False),
        sa.Column("default_config", JSON_COL, nullable=False),
        sa.Column("acceptance_template", JSON_COL, nullable=False),
        sa.Column("estimate_model", JSON_COL, nullable=False),
        sa.Column("rule_slots", JSON_COL, nullable=False),
        sa.Column("process_slots", JSON_COL, nullable=False),
        sa.Column("intent_patterns", JSON_COL, nullable=False),
        sa.Column("examples", JSON_COL, nullable=False),
        sa.Column("content_hash", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("supersedes_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("published_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("published_by", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft','review','published','deprecated')",
            name="ck_capability_template_version_status",
        ),
        sa.ForeignKeyConstraint(
            ["supersedes_id"],
            ["capability_template_version.id"],
            name="fk_capability_template_version_supersedes",
        ),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["capability_template.id"],
            name="fk_capability_template_version_template",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name="fk_capability_template_version_tenant"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("template_id", "semver", name="uq_capability_template_version_semver"),
    )
    op.create_index(
        op.f("ix_capability_template_version_content_hash"),
        "capability_template_version",
        ["content_hash"],
        unique=False,
    )
    op.create_index(
        op.f("ix_capability_template_version_published_at"),
        "capability_template_version",
        ["published_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_capability_template_version_semver"),
        "capability_template_version",
        ["semver"],
        unique=False,
    )
    op.create_index(
        op.f("ix_capability_template_version_status"),
        "capability_template_version",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_capability_template_version_supersedes_id"),
        "capability_template_version",
        ["supersedes_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_capability_template_version_template_id"),
        "capability_template_version",
        ["template_id"],
        unique=False,
    )
    op.create_index(
        "ix_capability_template_version_template_status",
        "capability_template_version",
        ["template_id", "status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_capability_template_version_tenant_id"),
        "capability_template_version",
        ["tenant_id"],
        unique=False,
    )

    op.add_column("atom", sa.Column("module_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True))
    op.create_index("ix_atom_business_module_status", "atom", ["module_id", "status"])
    op.create_index(op.f("ix_atom_module_id"), "atom", ["module_id"])
    op.create_foreign_key("fk_atom_module_id", "atom", "atom_family", ["module_id"], ["id"])

    op.add_column(
        "atom_capability_binding",
        sa.Column("template_version_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "atom_capability_binding",
        sa.Column("reviewed_by", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "atom_capability_binding",
        sa.Column("reviewed_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
    )
    op.create_index(
        op.f("ix_atom_capability_binding_reviewed_at"),
        "atom_capability_binding",
        ["reviewed_at"],
    )
    op.create_index(
        op.f("ix_atom_capability_binding_reviewed_by"),
        "atom_capability_binding",
        ["reviewed_by"],
    )
    op.create_index(
        op.f("ix_atom_capability_binding_template_version_id"),
        "atom_capability_binding",
        ["template_version_id"],
    )
    op.create_foreign_key(
        "fk_atom_capability_binding_template_version",
        "atom_capability_binding",
        "capability_template_version",
        ["template_version_id"],
        ["id"],
    )

    op.add_column(
        "atom_family",
        sa.Column("parent_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "atom_family",
        sa.Column(
            "kind",
            sqlmodel.sql.sqltypes.AutoString(),
            nullable=False,
            server_default="legacy_capability_family",
        ),
    )
    op.add_column(
        "atom_family",
        sa.Column("owner_team", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "atom_family",
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "atom_family", sa.Column("path", sqlmodel.sql.sqltypes.AutoString(), nullable=True)
    )
    op.add_column(
        "atom_family",
        sa.Column("is_navigable", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "atom_family",
        sa.Column(
            "updated_at",
            sqlmodel.sql.sqltypes.UTCDateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_check_constraint(
        "ck_atom_family_kind",
        "atom_family",
        "kind IN ('business_module','legacy_capability_family')",
    )
    op.create_index(op.f("ix_atom_family_is_navigable"), "atom_family", ["is_navigable"])
    op.create_index(op.f("ix_atom_family_kind"), "atom_family", ["kind"])
    op.create_index("ix_atom_family_kind_status", "atom_family", ["kind", "status"])
    op.create_index(op.f("ix_atom_family_owner_team"), "atom_family", ["owner_team"])
    op.create_index(op.f("ix_atom_family_parent_id"), "atom_family", ["parent_id"])
    op.create_index("ix_atom_family_parent_sort", "atom_family", ["parent_id", "sort_order"])
    op.create_index(op.f("ix_atom_family_path"), "atom_family", ["path"])
    op.create_index(op.f("ix_atom_family_sort_order"), "atom_family", ["sort_order"])
    op.create_index("ix_atom_family_tenant_path", "atom_family", ["tenant_id", "path"])
    op.create_foreign_key(
        "fk_atom_family_parent", "atom_family", "atom_family", ["parent_id"], ["id"]
    )
    op.execute("UPDATE atom_family SET path = module_path WHERE path IS NULL")

    op.add_column(
        "atom_search",
        sa.Column("module_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.add_column(
        "atom_search",
        sa.Column(
            "capability_template_ids",
            JSON_COL,
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "atom_search",
        sa.Column("object_type", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.create_index(op.f("ix_atom_search_module_id"), "atom_search", ["module_id"])
    op.create_index(op.f("ix_atom_search_object_type"), "atom_search", ["object_type"])
    op.create_foreign_key(
        "fk_atom_search_module_id", "atom_search", "atom_family", ["module_id"], ["id"]
    )

    op.add_column(
        "capability_template",
        sa.Column("current_version_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
    )
    op.create_index(
        op.f("ix_capability_template_current_version_id"),
        "capability_template",
        ["current_version_id"],
    )

    from app.core.rls import _enable_statements

    for statement in _enable_statements("capability_template_version"):
        op.execute(statement)


def downgrade() -> None:
    from app.core.rls import _disable_statements

    for statement in _disable_statements("capability_template_version"):
        op.execute(statement)

    op.drop_index(
        op.f("ix_capability_template_current_version_id"), table_name="capability_template"
    )
    op.drop_column("capability_template", "current_version_id")

    op.drop_constraint("fk_atom_search_module_id", "atom_search", type_="foreignkey")
    op.drop_index(op.f("ix_atom_search_object_type"), table_name="atom_search")
    op.drop_index(op.f("ix_atom_search_module_id"), table_name="atom_search")
    op.drop_column("atom_search", "object_type")
    op.drop_column("atom_search", "capability_template_ids")
    op.drop_column("atom_search", "module_id")

    op.drop_constraint("fk_atom_family_parent", "atom_family", type_="foreignkey")
    op.drop_index("ix_atom_family_tenant_path", table_name="atom_family")
    op.drop_index(op.f("ix_atom_family_sort_order"), table_name="atom_family")
    op.drop_index(op.f("ix_atom_family_path"), table_name="atom_family")
    op.drop_index("ix_atom_family_parent_sort", table_name="atom_family")
    op.drop_index(op.f("ix_atom_family_parent_id"), table_name="atom_family")
    op.drop_index(op.f("ix_atom_family_owner_team"), table_name="atom_family")
    op.drop_index("ix_atom_family_kind_status", table_name="atom_family")
    op.drop_index(op.f("ix_atom_family_kind"), table_name="atom_family")
    op.drop_index(op.f("ix_atom_family_is_navigable"), table_name="atom_family")
    op.drop_constraint("ck_atom_family_kind", "atom_family", type_="check")
    op.drop_column("atom_family", "updated_at")
    op.drop_column("atom_family", "is_navigable")
    op.drop_column("atom_family", "path")
    op.drop_column("atom_family", "sort_order")
    op.drop_column("atom_family", "owner_team")
    op.drop_column("atom_family", "kind")
    op.drop_column("atom_family", "parent_id")

    op.drop_constraint(
        "fk_atom_capability_binding_template_version",
        "atom_capability_binding",
        type_="foreignkey",
    )
    op.drop_index(
        op.f("ix_atom_capability_binding_template_version_id"),
        table_name="atom_capability_binding",
    )
    op.drop_index(
        op.f("ix_atom_capability_binding_reviewed_by"),
        table_name="atom_capability_binding",
    )
    op.drop_index(
        op.f("ix_atom_capability_binding_reviewed_at"),
        table_name="atom_capability_binding",
    )
    op.drop_column("atom_capability_binding", "reviewed_at")
    op.drop_column("atom_capability_binding", "reviewed_by")
    op.drop_column("atom_capability_binding", "template_version_id")

    op.drop_constraint("fk_atom_module_id", "atom", type_="foreignkey")
    op.drop_index(op.f("ix_atom_module_id"), table_name="atom")
    op.drop_index("ix_atom_business_module_status", table_name="atom")
    op.drop_column("atom", "module_id")

    op.drop_index(
        op.f("ix_capability_template_version_tenant_id"),
        table_name="capability_template_version",
    )
    op.drop_index(
        "ix_capability_template_version_template_status",
        table_name="capability_template_version",
    )
    op.drop_index(
        op.f("ix_capability_template_version_template_id"),
        table_name="capability_template_version",
    )
    op.drop_index(
        op.f("ix_capability_template_version_supersedes_id"),
        table_name="capability_template_version",
    )
    op.drop_index(
        op.f("ix_capability_template_version_status"),
        table_name="capability_template_version",
    )
    op.drop_index(
        op.f("ix_capability_template_version_semver"),
        table_name="capability_template_version",
    )
    op.drop_index(
        op.f("ix_capability_template_version_published_at"),
        table_name="capability_template_version",
    )
    op.drop_index(
        op.f("ix_capability_template_version_content_hash"),
        table_name="capability_template_version",
    )
    op.drop_table("capability_template_version")
