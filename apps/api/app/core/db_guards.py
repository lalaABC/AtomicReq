"""PostgreSQL guards that protect published atom versions.

These are created both by Alembic and by create_all() so tests and local
development get the same database-level guarantees as production.
"""

from sqlalchemy import text

ATOM_VERSION_GUARD_SQL = [
    """
    CREATE OR REPLACE FUNCTION atomicreq_atom_version_guard()
    RETURNS trigger AS $$
    BEGIN
        IF TG_OP = 'DELETE' THEN
            IF OLD.status = 'published' THEN
                RAISE EXCEPTION 'published atom_version cannot be deleted';
            END IF;
            RETURN OLD;
        END IF;

        IF OLD.status = 'published' THEN
            IF NEW.status NOT IN ('published', 'deprecated') THEN
                RAISE EXCEPTION 'published atom_version status can only move to deprecated';
            END IF;
            IF OLD.statement IS DISTINCT FROM NEW.statement
               OR OLD.scope IS DISTINCT FROM NEW.scope
               OR OLD.content IS DISTINCT FROM NEW.content
               OR OLD.rules IS DISTINCT FROM NEW.rules
               OR OLD.exclusions IS DISTINCT FROM NEW.exclusions
               OR OLD.estimate IS DISTINCT FROM NEW.estimate
               OR OLD.acceptance IS DISTINCT FROM NEW.acceptance
               OR OLD.semver IS DISTINCT FROM NEW.semver
               OR OLD.atom_id IS DISTINCT FROM NEW.atom_id
               OR OLD.content_hash IS DISTINCT FROM NEW.content_hash
            THEN
                RAISE EXCEPTION 'published atom_version content is immutable';
            END IF;
        END IF;
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    """,
    "DROP TRIGGER IF EXISTS trg_atom_version_guard_update ON atom_version;",
    """
    CREATE TRIGGER trg_atom_version_guard_update
    BEFORE UPDATE ON atom_version
    FOR EACH ROW EXECUTE FUNCTION atomicreq_atom_version_guard();
    """,
    "DROP TRIGGER IF EXISTS trg_atom_version_guard_delete ON atom_version;",
    """
    CREATE TRIGGER trg_atom_version_guard_delete
    BEFORE DELETE ON atom_version
    FOR EACH ROW EXECUTE FUNCTION atomicreq_atom_version_guard();
    """,
]

ATOM_CURRENT_VERSION_GUARD_SQL = [
    """
    CREATE OR REPLACE FUNCTION atomicreq_atom_current_version_guard()
    RETURNS trigger AS $$
    BEGIN
        IF NEW.current_version_id IS NOT NULL THEN
            IF NOT EXISTS (
                SELECT 1 FROM atom_version
                WHERE id = NEW.current_version_id AND atom_id = NEW.id
            ) THEN
                RAISE EXCEPTION 'atom.current_version_id must reference a version of the same atom';
            END IF;
        END IF;
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    """,
    "DROP TRIGGER IF EXISTS trg_atom_current_version_guard ON atom;",
    """
    CREATE TRIGGER trg_atom_current_version_guard
    BEFORE INSERT OR UPDATE ON atom
    FOR EACH ROW EXECUTE FUNCTION atomicreq_atom_current_version_guard();
    """,
]

ATOM_CURRENT_VERSION_GUARD_DROP_SQL = [
    "DROP TRIGGER IF EXISTS trg_atom_current_version_guard ON atom;",
    "DROP FUNCTION IF EXISTS atomicreq_atom_current_version_guard();",
]

ATOM_VERSION_GUARD_DROP_SQL = [
    "DROP TRIGGER IF EXISTS trg_atom_version_guard_update ON atom_version;",
    "DROP TRIGGER IF EXISTS trg_atom_version_guard_delete ON atom_version;",
    "DROP FUNCTION IF EXISTS atomicreq_atom_version_guard();",
]


def ensure_atom_version_guards(connection) -> None:
    for statement in ATOM_VERSION_GUARD_SQL:
        connection.execute(text(statement))


def ensure_atom_current_version_guard(connection) -> None:
    for statement in ATOM_CURRENT_VERSION_GUARD_SQL:
        connection.execute(text(statement))
