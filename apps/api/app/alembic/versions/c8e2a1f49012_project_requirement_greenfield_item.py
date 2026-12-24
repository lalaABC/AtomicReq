"""Support greenfield project requirements without binding atom_version_id."""

import sqlalchemy as sa
import sqlmodel

from alembic import op

revision = "c8e2a1f49012"
down_revision = "b214ce180622"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "project_requirement",
        "atom_version_id",
        existing_type=sqlmodel.sql.sqltypes.AutoString(),
        nullable=True,
    )
    op.add_column(
        "project_requirement",
        sa.Column(
            "origin",
            sqlmodel.sql.sqltypes.AutoString(),
            nullable=False,
            server_default="reuse",
        ),
    )
    op.add_column(
        "project_requirement",
        sa.Column(
            "custom_module_path",
            sqlmodel.sql.sqltypes.AutoString(),
            nullable=True,
        ),
    )
    op.add_column(
        "project_requirement",
        sa.Column("description", sa.Text(), nullable=True),
    )
    op.create_index(
        op.f("ix_project_requirement_origin"),
        "project_requirement",
        ["origin"],
        unique=False,
    )
    op.create_index(
        op.f("ix_project_requirement_custom_module_path"),
        "project_requirement",
        ["custom_module_path"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        op.f("ix_project_requirement_custom_module_path"),
        table_name="project_requirement",
    )
    op.drop_index(
        op.f("ix_project_requirement_origin"),
        table_name="project_requirement",
    )
    op.drop_column("project_requirement", "description")
    op.drop_column("project_requirement", "custom_module_path")
    op.drop_column("project_requirement", "origin")
    op.alter_column(
        "project_requirement",
        "atom_version_id",
        existing_type=sqlmodel.sql.sqltypes.AutoString(),
        nullable=False,
    )
