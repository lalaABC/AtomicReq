"""Add RBAC roles and multi-role user bindings.

Revision ID: c9d0e1f2a3b4
Revises: c8d9e0f1a2b3
Create Date: 2026-12-02 10:25:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c9d0e1f2a3b4"
down_revision: str | None = "c8d9e0f1a2b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE rbac_role (
            id VARCHAR PRIMARY KEY,
            tenant_id VARCHAR NOT NULL REFERENCES tenant(id),
            code VARCHAR NOT NULL,
            name VARCHAR NOT NULL,
            description TEXT,
            is_system BOOLEAN NOT NULL DEFAULT FALSE,
            data_scope VARCHAR NOT NULL DEFAULT 'own',
            permissions JSONB NOT NULL DEFAULT '[]'::jsonb,
            created_at TIMESTAMP NOT NULL,
            updated_at TIMESTAMP NOT NULL,
            CONSTRAINT uq_rbac_role_tenant_code UNIQUE (tenant_id, code),
            CONSTRAINT ck_rbac_role_data_scope
                CHECK (data_scope IN ('own','department','all'))
        )
        """
    )
    op.execute("CREATE INDEX ix_rbac_role_tenant_id ON rbac_role(tenant_id)")
    op.execute("CREATE INDEX ix_rbac_role_code ON rbac_role(code)")
    op.execute("CREATE INDEX ix_rbac_role_is_system ON rbac_role(is_system)")
    op.execute("CREATE INDEX ix_rbac_role_data_scope ON rbac_role(data_scope)")
    op.execute("CREATE INDEX ix_rbac_role_tenant_system ON rbac_role(tenant_id, is_system)")

    op.execute(
        """
        CREATE TABLE user_role_binding (
            id VARCHAR PRIMARY KEY,
            tenant_id VARCHAR NOT NULL REFERENCES tenant(id),
            user_id VARCHAR NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
            role_id VARCHAR NOT NULL REFERENCES rbac_role(id) ON DELETE CASCADE,
            created_at TIMESTAMP NOT NULL,
            CONSTRAINT uq_user_role_binding_user_role UNIQUE (user_id, role_id)
        )
        """
    )
    op.execute("CREATE INDEX ix_user_role_binding_tenant_id ON user_role_binding(tenant_id)")
    op.execute("CREATE INDEX ix_user_role_binding_user_id ON user_role_binding(user_id)")
    op.execute("CREATE INDEX ix_user_role_binding_role_id ON user_role_binding(role_id)")
    op.execute(
        "CREATE INDEX ix_user_role_binding_tenant_user ON user_role_binding(tenant_id, user_id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE user_role_binding")
    op.execute("DROP TABLE rbac_role")
