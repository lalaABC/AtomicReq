"""project memory ledger

Revision ID: a3f1c9d2b7e4
Revises: 9c4e7b2d8a15
Create Date: 2026-12-07 10:00:00.000000
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

from app.core.rls import _disable_statements, _enable_statements
from sqlalchemy import text

from alembic import op

revision: str = "a3f1c9d2b7e4"
down_revision: str | None = "9c4e7b2d8a15"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CREATE_TABLE_SQL = """
CREATE TABLE project_memory (
    id VARCHAR PRIMARY KEY,
    tenant_id VARCHAR NOT NULL REFERENCES tenant(id),
    project_id VARCHAR REFERENCES project(id),
    category VARCHAR NOT NULL,
    content TEXT NOT NULL,
    status VARCHAR NOT NULL DEFAULT 'pending',
    source VARCHAR NOT NULL,
    source_ref JSONB NOT NULL DEFAULT '{}'::jsonb,
    supersedes_id VARCHAR REFERENCES project_memory(id),
    proposed_by VARCHAR,
    confirmed_by VARCHAR,
    confirmed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    CONSTRAINT ck_project_memory_category
        CHECK (category IN ('fact','decision','preference')),
    CONSTRAINT ck_project_memory_status
        CHECK (status IN ('pending','active','rejected','superseded','withdrawn')),
    CONSTRAINT ck_project_memory_source
        CHECK (source IN ('system','human','ai','question','candidate_reject'))
)
"""

_INSERT_MEMORY_SQL = """
INSERT INTO project_memory (
    id, tenant_id, project_id, category, content, status, source, source_ref,
    confirmed_by, confirmed_at, created_at, updated_at
) VALUES (
    :id, :tenant_id, :project_id, 'fact', :content, 'active', 'system',
    CAST(:source_ref AS jsonb), :confirmed_by, :confirmed_at, now(), now()
)
ON CONFLICT DO NOTHING
"""


def _initial_profile_content(name: str | None, brief: str | None) -> str:
    """与 project_memory_service._initial_profile_content 逐字一致（测试守护）。

    Python 的 strip() 去掉全部空白，SQL 的 btrim() 只去空格；回填放 Python 里
    计算才能保证新旧项目写出的文案完全相同。
    """
    clean_name = (name or "").strip()
    clean_brief = (brief or "").strip()
    if clean_brief:
        return f"项目名称：{clean_name}\n业务描述：{clean_brief}"
    return f"项目名称：{clean_name}"


def _backfill() -> None:
    """给存量项目各补一条档案记忆。

    project 表开启了 FORCE RLS，未设置 app.tenant_id 时 SELECT 会静默返回 0 行；
    这里逐租户设置会话级租户，再按租户回填，不依赖迁移角色绕过 RLS。
    """
    bind = op.get_bind()
    tenant_ids = bind.execute(text("SELECT id FROM tenant")).scalars().all()
    for tenant_id in tenant_ids:
        bind.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": tenant_id},
        )
        rows = (
            bind.execute(
                text(
                    """
                SELECT p.id, p.tenant_id, p.name, p.initial_brief, p.created_by
                FROM project p
                WHERE p.tenant_id = :tenant_id
                  AND NOT EXISTS (
                      SELECT 1 FROM project_memory m WHERE m.project_id = p.id
                  )
                """
                ),
                {"tenant_id": tenant_id},
            )
            .mappings()
            .all()
        )
        for row in rows:
            created_by = row["created_by"]
            bind.execute(
                text(_INSERT_MEMORY_SQL),
                {
                    "id": f"pmem_{uuid4().hex[:24]}",
                    "tenant_id": row["tenant_id"],
                    "project_id": row["id"],
                    "content": _initial_profile_content(row["name"], row["initial_brief"]),
                    "source_ref": '{"kind": "project_profile"}',
                    "confirmed_by": created_by,
                    # 没有创建人就不伪造确认时间，避免 active 却没有 confirmed_by。
                    "confirmed_at": datetime.now(UTC) if created_by else None,
                },
            )
    # 迁移结束前清空会话级租户，避免同一次 alembic run 里后续迁移继承租户上下文。
    bind.execute(text("SELECT set_config('app.tenant_id', '', true)"))


# 每个项目只允许一条系统档案事实：数据库兜底，不依赖应用层先查后插。
# 与模型的 Index(postgresql_where=...) 和服务的 ON CONFLICT 推断条件必须一致。
_PROFILE_UNIQUE_INDEX_SQL = """
CREATE UNIQUE INDEX uq_project_memory_profile ON project_memory (project_id)
WHERE source = 'system' AND source_ref->>'kind' = 'project_profile'
"""


def upgrade() -> None:
    op.execute(_CREATE_TABLE_SQL)
    # 查询只有两种形状：租户级列表（tenant_id）与项目内按状态取（project_id, status）。
    # 其余单列索引当前没有查询命中，复合索引也已覆盖 project_id 前缀，故不建。
    op.execute("CREATE INDEX ix_project_memory_tenant_id ON project_memory (tenant_id)")
    op.execute(
        "CREATE INDEX ix_project_memory_project_status ON project_memory (project_id, status)"
    )
    # 先建唯一索引再回填：并发迁移或旧实例回填时由数据库拦住重复行。
    op.execute(_PROFILE_UNIQUE_INDEX_SQL)
    # 先回填再启用 RLS：启用后 INSERT 需要 app.tenant_id，迁移连接未必带得动。
    _backfill()
    for statement in _enable_statements("project_memory"):
        op.execute(statement)


def downgrade() -> None:
    for statement in _disable_statements("project_memory"):
        op.execute(statement)
    op.execute("DROP TABLE project_memory")
