"""L1 industry solution, L2 module variants, items, and solution bindings.

Revision ID: c7d8e9f0a1b2
Revises: c8e2a1f49012
Create Date: 2026-12-01 20:10:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c7d8e9f0a1b2"
down_revision: str | None = "c8e2a1f49012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE industry_solution (
            id VARCHAR PRIMARY KEY,
            tenant_id VARCHAR NOT NULL REFERENCES tenant(id),
            industry_name VARCHAR NOT NULL,
            code VARCHAR NOT NULL,
            name VARCHAR NOT NULL,
            description TEXT,
            terminals JSONB NOT NULL DEFAULT '[]'::jsonb,
            tech_stack JSONB NOT NULL DEFAULT '{}'::jsonb,
            disabled_atom_codes JSONB NOT NULL DEFAULT '[]'::jsonb,
            rule_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
            flow_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
            status VARCHAR NOT NULL DEFAULT 'draft',
            created_at TIMESTAMP NOT NULL,
            updated_at TIMESTAMP NOT NULL,
            CONSTRAINT uq_industry_solution_tenant_code UNIQUE (tenant_id, code),
            CONSTRAINT ck_industry_solution_status
                CHECK (status IN ('draft','active','archived'))
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_industry_solution_tenant_industry "
        "ON industry_solution(tenant_id, industry_name)"
    )
    op.execute(
        "CREATE INDEX ix_industry_solution_tenant_status "
        "ON industry_solution(tenant_id, status)"
    )
    op.execute("CREATE INDEX ix_industry_solution_code ON industry_solution(code)")
    op.execute("CREATE INDEX ix_industry_solution_updated_at ON industry_solution(updated_at)")

    op.execute(
        """
        CREATE TABLE module_variant (
            id VARCHAR PRIMARY KEY,
            tenant_id VARCHAR NOT NULL REFERENCES tenant(id),
            module_id VARCHAR REFERENCES atom_family(id),
            code VARCHAR NOT NULL,
            name VARCHAR NOT NULL,
            diff_note TEXT,
            tech_stack JSONB NOT NULL DEFAULT '[]'::jsonb,
            status VARCHAR NOT NULL DEFAULT 'draft',
            created_at TIMESTAMP NOT NULL,
            updated_at TIMESTAMP NOT NULL,
            CONSTRAINT uq_module_variant_tenant_code UNIQUE (tenant_id, code),
            CONSTRAINT ck_module_variant_status
                CHECK (status IN ('draft','active','archived'))
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_module_variant_tenant_module ON module_variant(tenant_id, module_id)"
    )
    op.execute(
        "CREATE INDEX ix_module_variant_tenant_status ON module_variant(tenant_id, status)"
    )
    op.execute("CREATE INDEX ix_module_variant_code ON module_variant(code)")
    op.execute("CREATE INDEX ix_module_variant_updated_at ON module_variant(updated_at)")

    op.execute(
        """
        CREATE TABLE module_variant_item (
            id VARCHAR PRIMARY KEY,
            tenant_id VARCHAR NOT NULL REFERENCES tenant(id),
            module_variant_id VARCHAR NOT NULL REFERENCES module_variant(id),
            atom_id VARCHAR NOT NULL REFERENCES atom(id),
            atom_version_id VARCHAR NOT NULL REFERENCES atom_version(id),
            feature_group VARCHAR NOT NULL DEFAULT '默认分组',
            requirement_mode VARCHAR NOT NULL DEFAULT 'required',
            sort_order INTEGER NOT NULL DEFAULT 0,
            local_estimate_override JSONB,
            CONSTRAINT uq_module_variant_item_variant_atom
                UNIQUE (module_variant_id, atom_id),
            CONSTRAINT ck_module_variant_item_requirement_mode
                CHECK (requirement_mode IN ('required','optional'))
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_module_variant_item_variant_sort "
        "ON module_variant_item(module_variant_id, sort_order)"
    )
    op.execute(
        "CREATE INDEX ix_module_variant_item_tenant_atom "
        "ON module_variant_item(tenant_id, atom_id)"
    )
    op.execute(
        "CREATE INDEX ix_module_variant_item_atom_version "
        "ON module_variant_item(atom_version_id)"
    )

    op.execute(
        """
        CREATE TABLE solution_module_binding (
            id VARCHAR PRIMARY KEY,
            tenant_id VARCHAR NOT NULL REFERENCES tenant(id),
            solution_id VARCHAR NOT NULL REFERENCES industry_solution(id),
            module_variant_id VARCHAR NOT NULL REFERENCES module_variant(id),
            sort_order INTEGER NOT NULL DEFAULT 0,
            CONSTRAINT uq_solution_module_binding_pair
                UNIQUE (solution_id, module_variant_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_solution_module_binding_solution_sort "
        "ON solution_module_binding(solution_id, sort_order)"
    )
    op.execute(
        "CREATE INDEX ix_solution_module_binding_tenant_variant "
        "ON solution_module_binding(tenant_id, module_variant_id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE solution_module_binding")
    op.execute("DROP TABLE module_variant_item")
    op.execute("DROP TABLE module_variant")
    op.execute("DROP TABLE industry_solution")
