"""Request-scoped tenant context used by PostgreSQL RLS."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import text
from sqlmodel import Session

from app.core.config import settings

current_tenant_id: ContextVar[str | None] = ContextVar("current_tenant_id", default=None)


@contextmanager
def tenant_scope(tenant_id: str) -> Iterator[None]:
    token = current_tenant_id.set(tenant_id)
    try:
        yield
    finally:
        current_tenant_id.reset(token)


def bind_tenant(session: Session, tenant_id: str) -> None:
    """Set the tenant for the current transaction and the surrounding task."""
    if not settings.RLS_ENABLED:
        return
    current_tenant_id.set(tenant_id)
    session.execute(
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": tenant_id},
    )
