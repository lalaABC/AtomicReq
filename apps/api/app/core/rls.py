"""PostgreSQL row-level security for tenant-owned tables.

Policies compare ``tenant_id`` with the session setting ``app.tenant_id``.
The application sets that setting transaction-locally from the JWT tenant
claim when ``RLS_ENABLED`` is true. Table owners and superusers still bypass
RLS unless ``FORCE ROW LEVEL SECURITY`` is set, which these statements do.
"""

from sqlalchemy import text

RLS_POLICY_NAME = "tenant_isolation"

# Top-level entities that own a tenant_id column. Child tables are reached
# through these parents and are protected by service-level parent checks.
TENANT_TABLES = (
    "app_user",
    "atom",
    "atom_family",
    "atom_capability_binding",
    "agent_assembly_run",
    "agent_assembly_candidate",
    "agent_assembly_review",
    "capability_template",
    "capability_template_version",
    "atom_search",
    "atom_version",
    "audit_event",
    "baseline",
    "baseline_item",
    "business_process",
    "business_process_step",
    "business_process_version",
    "business_rule",
    "business_rule_binding",
    "business_rule_version",
    "candidate_requirement",
    "change_request",
    "composition_template",
    "customer",
    "delivery_capability",
    "department",
    "document_manifest",
    "document_template",
    "document_version",
    "export_job",
    "project",
    "project_member",
    "project_flow",
    "project_memory",
    "project_process_config",
    "project_requirement",
    "project_rule_config",
    "prototype",
    "prototype_annotation",
    "prototype_run",
    "quote_observation",
    "requirement_variant",
    "source_blob",
    "source_document",
    "test_case",
)


CHILD_POLICY_SQL = {
    "source_fragment": (
        "EXISTS (SELECT 1 FROM source_document d WHERE d.id = source_fragment.document_id "
        "AND d.tenant_id = current_setting('app.tenant_id', true))"
    ),
    "variant_option": (
        "EXISTS (SELECT 1 FROM atom_version v WHERE v.id = variant_option.atom_version_id "
        "AND v.tenant_id = current_setting('app.tenant_id', true))"
    ),
    "atom_dependency": (
        "EXISTS (SELECT 1 FROM atom_version v WHERE v.id = atom_dependency.source_version_id "
        "AND v.tenant_id = current_setting('app.tenant_id', true))"
    ),
    "composition_item": (
        "EXISTS (SELECT 1 FROM composition_template t WHERE t.id = composition_item.template_id "
        "AND t.tenant_id = current_setting('app.tenant_id', true))"
    ),
    "project_delivery_item": (
        "EXISTS (SELECT 1 FROM project p WHERE p.id = project_delivery_item.project_id "
        "AND p.tenant_id = current_setting('app.tenant_id', true))"
    ),
    "acceptance_criterion": (
        "(owner_type = 'atom_version' AND EXISTS (SELECT 1 FROM atom_version v "
        "WHERE v.id = acceptance_criterion.owner_id "
        "AND v.tenant_id = current_setting('app.tenant_id', true))) OR "
        "(owner_type = 'project_requirement' AND EXISTS (SELECT 1 FROM project_requirement r "
        "WHERE r.id = acceptance_criterion.owner_id "
        "AND r.tenant_id = current_setting('app.tenant_id', true)))"
    ),
    "test_case_trace": (
        "EXISTS (SELECT 1 FROM test_case tc WHERE tc.id = test_case_trace.test_case_id "
        "AND tc.tenant_id = current_setting('app.tenant_id', true))"
    ),
}


def _enable_statements(table: str) -> list[str]:
    return [
        f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY;',
        f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY;',
        f'DROP POLICY IF EXISTS {RLS_POLICY_NAME} ON "{table}";',
        f"""
        CREATE POLICY {RLS_POLICY_NAME} ON "{table}"
        USING (tenant_id = current_setting('app.tenant_id', true))
        WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
        """,
    ]


def _disable_statements(table: str) -> list[str]:
    return [
        f'DROP POLICY IF EXISTS {RLS_POLICY_NAME} ON "{table}";',
        f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY;',
    ]


RLS_ENABLE_SQL = [statement for table in TENANT_TABLES for statement in _enable_statements(table)]
RLS_DISABLE_SQL = [
    statement for table in reversed(TENANT_TABLES) for statement in _disable_statements(table)
]


def _child_enable_statements(table: str) -> list[str]:
    condition = CHILD_POLICY_SQL[table]
    return [
        f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY;',
        f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY;',
        f'DROP POLICY IF EXISTS {RLS_POLICY_NAME} ON "{table}";',
        f"""
        CREATE POLICY {RLS_POLICY_NAME} ON "{table}"
        USING ({condition})
        WITH CHECK ({condition});
        """,
    ]


def _child_disable_statements(table: str) -> list[str]:
    return [
        f'DROP POLICY IF EXISTS {RLS_POLICY_NAME} ON "{table}";',
        f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY;',
    ]


RLS_CHILD_ENABLE_SQL = [
    statement for table in CHILD_POLICY_SQL for statement in _child_enable_statements(table)
]
RLS_CHILD_DISABLE_SQL = [
    statement
    for table in reversed(list(CHILD_POLICY_SQL))
    for statement in _child_disable_statements(table)
]


RLS_POLICY_TABLES = (*TENANT_TABLES, *CHILD_POLICY_SQL)


def drop_rls_policies(connection) -> None:
    """Drop policies before metadata.drop_all(); child policies depend on parents."""
    existing = {
        row[0]
        for row in connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        ).all()
    }
    for table in RLS_POLICY_TABLES:
        if table in existing:
            connection.execute(text(f'DROP POLICY IF EXISTS {RLS_POLICY_NAME} ON "{table}"'))


def ensure_rls_policies(connection) -> None:
    """幂等确保 RLS 与策略就绪：已开启且策略存在时跳过 ALTER TABLE，避免热重载抢表级排他锁。"""
    table_flags = {
        row[0]: (bool(row[1]), bool(row[2]))
        for row in connection.execute(
            text(
                "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity "
                "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind = 'r'"
            )
        ).all()
    }
    existing_policies = {
        row[0]
        for row in connection.execute(
            text(
                "SELECT tablename FROM pg_policies "
                "WHERE schemaname = 'public' AND policyname = :name"
            ),
            {"name": RLS_POLICY_NAME},
        ).all()
    }
    for table in TENANT_TABLES:
        if table_flags.get(table) == (True, True) and table in existing_policies:
            continue
        for statement in _enable_statements(table):
            connection.execute(text(statement))
    for table in CHILD_POLICY_SQL:
        if table_flags.get(table) == (True, True) and table in existing_policies:
            continue
        for statement in _child_enable_statements(table):
            connection.execute(text(statement))
