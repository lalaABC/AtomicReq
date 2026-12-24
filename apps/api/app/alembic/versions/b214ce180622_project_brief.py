"""Keep the initial customer brief with its project."""

import sqlalchemy as sa

from alembic import op

revision = "b214ce180622"
down_revision = "a719b4c50601"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("project", sa.Column("initial_brief", sa.Text()))


def downgrade():
    op.drop_column("project", "initial_brief")
