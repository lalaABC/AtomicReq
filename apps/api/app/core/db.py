from collections.abc import Generator

from sqlalchemy import event, text
from sqlmodel import Session, SQLModel, create_engine

from app.core.config import settings
from app.core.rls_context import current_tenant_id

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)


@event.listens_for(Session, "after_begin")
def _apply_tenant_context(_session, _transaction, connection) -> None:
    if not settings.RLS_ENABLED:
        return
    tenant_id = current_tenant_id.get()
    if tenant_id:
        connection.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": tenant_id},
        )


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


def drop_all() -> None:
    import app.models  # noqa: F401

    if settings.DATABASE_URL.startswith("postgresql"):
        # 业务表存在循环外键（xxx.current_version_id ↔ xxx_version.xxx_id），
        # SQLAlchemy 在约束未命名时无法排序 DROP。测试库直接用一条 CASCADE
        # 删除重建；生产走 Alembic，不经过这里。
        names = ", ".join(f'"{table.name}"' for table in SQLModel.metadata.tables.values())
        if names:
            with engine.begin() as connection:
                connection.execute(text(f"DROP TABLE IF EXISTS {names} CASCADE"))
        return
    SQLModel.metadata.drop_all(engine)


def create_all() -> None:
    # Import models so SQLModel.metadata is populated before create_all.
    import app.models  # noqa: F401

    # Trigram indexes in the search projection require this extension.
    if settings.DATABASE_URL.startswith("postgresql"):
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    SQLModel.metadata.create_all(engine)
    if settings.DATABASE_URL.startswith("postgresql"):
        from app.core.db_guards import (
            ensure_atom_current_version_guard,
            ensure_atom_version_guards,
        )
        from app.core.rls import ensure_rls_policies

        with engine.begin() as connection:
            ensure_atom_version_guards(connection)
            ensure_atom_current_version_guard(connection)
            ensure_rls_policies(connection)
