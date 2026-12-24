"""project level flows and run flow output

Revision ID: b7c8d9e0f1a2
Revises: d0e1f2a3b4c5
Create Date: 2026-12-05 00:30:00.000000
"""

from collections.abc import Sequence

from alembic import op

from app.core.rls import _disable_statements, _enable_statements

revision: str = "b7c8d9e0f1a2"
down_revision: str | None = "d0e1f2a3b4c5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE project_flow (
            id VARCHAR PRIMARY KEY,
            tenant_id VARCHAR NOT NULL REFERENCES tenant(id),
            project_id VARCHAR NOT NULL REFERENCES project(id),
            flow_key VARCHAR NOT NULL,
            title VARCHAR NOT NULL,
            steps JSONB NOT NULL DEFAULT '[]'::jsonb,
            related_requirement_codes JSONB NOT NULL DEFAULT '[]'::jsonb,
            source VARCHAR NOT NULL DEFAULT 'agent',
            status VARCHAR NOT NULL DEFAULT 'draft',
            assembly_run_id VARCHAR REFERENCES agent_assembly_run(id),
            note TEXT,
            created_at TIMESTAMP NOT NULL DEFAULT now(),
            updated_at TIMESTAMP NOT NULL DEFAULT now(),
            CONSTRAINT uq_project_flow_key UNIQUE (project_id, flow_key),
            CONSTRAINT ck_project_flow_status CHECK (status IN ('draft','confirmed','archived')),
            CONSTRAINT ck_project_flow_source CHECK (source IN ('agent','manual'))
        )
        """
    )
    op.execute("CREATE INDEX ix_project_flow_tenant_id ON project_flow (tenant_id)")
    op.execute("CREATE INDEX ix_project_flow_project_id ON project_flow (project_id)")
    op.execute("CREATE INDEX ix_project_flow_flow_key ON project_flow (flow_key)")
    op.execute("CREATE INDEX ix_project_flow_source ON project_flow (source)")
    op.execute("CREATE INDEX ix_project_flow_status ON project_flow (status)")
    op.execute(
        "CREATE INDEX ix_project_flow_assembly_run_id ON project_flow (assembly_run_id)"
    )
    op.execute(
        "CREATE INDEX ix_project_flow_project_status ON project_flow (project_id, status)"
    )
    op.execute(
        "ALTER TABLE agent_assembly_run ADD COLUMN assistant_flows JSONB "
        "NOT NULL DEFAULT '[]'::jsonb"
    )
    for statement in _enable_statements("project_flow"):
        op.execute(statement)


def downgrade() -> None:
    for statement in _disable_statements("project_flow"):
        op.execute(statement)
    op.execute("ALTER TABLE agent_assembly_run DROP COLUMN assistant_flows")
    op.execute("DROP TABLE project_flow")
