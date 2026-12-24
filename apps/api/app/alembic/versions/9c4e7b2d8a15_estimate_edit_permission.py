"""grant estimate.edit to reviewer and admin system roles

Revision ID: 9c4e7b2d8a15
Revises: e8f9a0b1c2d3
Create Date: 2026-12-05 12:30:00.000000
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9c4e7b2d8a15"
down_revision: str | None = "e8f9a0b1c2d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSION = "estimate.edit"


def _roles(conn) -> list[tuple[str, list[str]]]:
    rows = conn.execute(
        sa.text("select id, permissions from rbac_role where code in ('reviewer', 'admin')")
    ).mappings().all()
    return [(str(row["id"]), list(row["permissions"] or [])) for row in rows]


def _write(conn, role_id: str, permissions: list[str]) -> None:
    conn.execute(
        sa.text(
            "update rbac_role set permissions = cast(:perms as jsonb), updated_at = now() "
            "where id = :id"
        ),
        {"perms": json.dumps(permissions), "id": role_id},
    )


def upgrade() -> None:
    """已有租户的系统角色不会随模板自动更新，这里补齐新权限。"""
    conn = op.get_bind()
    for role_id, permissions in _roles(conn):
        if PERMISSION in permissions:
            continue
        _write(conn, role_id, [*permissions, PERMISSION])


def downgrade() -> None:
    conn = op.get_bind()
    for role_id, permissions in _roles(conn):
        if PERMISSION not in permissions:
            continue
        _write(conn, role_id, [item for item in permissions if item != PERMISSION])
