"""项目记忆账本 v2：主题槽位键 + 目录标题 + 取代链索引。

在存量数据上增量升级 project_memory 表：
1. 新增 title（目录索引一句话标题，存量行回填正文首行前 80 字）；
2. 新增 scope_key（主题槽位键，同主题自动取代旧版本）；
3. 分类与来源校验扩展：新增 exclusion / waiver 分类与 closure_review 来源；
4. 唯一档案索引 uq_project_memory_profile 的谓词收窄到 status='active'：
   档案记忆改为「同 scope_key 取代链」后，被取代的旧档案行必须让出唯一坑位，
   否则新档案行无法插入；索引名与防并发重复初始化的目的保持不变；
5. 新增部分索引 ix_project_memory_project_scope_active 支撑同主题取代查询。

升级与降级均幂等可重跑；全程不物理删除任何记忆行。
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "c5d6e7f8a9b0"
down_revision = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None

# 与模型 project_memory.py 的三处口径保持一致：唯一索引谓词、分类、来源。
_PROFILE_INDEX_NAME = "uq_project_memory_profile"
_PROFILE_INDEX_PREDICATE_V2 = (
    "status = 'active' AND source = 'system' AND source_ref->>'kind' = 'project_profile'"
)
_PROFILE_INDEX_PREDICATE_V1 = "source = 'system' AND source_ref->>'kind' = 'project_profile'"
_SCOPE_INDEX_NAME = "ix_project_memory_project_scope_active"
_SCOPE_INDEX_PREDICATE = "status = 'active' AND scope_key IS NOT NULL"


def upgrade() -> None:
    op.add_column(
        "project_memory",
        sa.Column("title", sa.String(length=120), nullable=False, server_default=""),
    )
    op.add_column(
        "project_memory",
        sa.Column("scope_key", sa.String(length=160), nullable=True),
    )
    # 存量回填：标题取正文首行前 80 字；系统档案行归入 profile:project 主题槽位。
    # project_memory 带 FORCE RLS，普通数据库角色必须逐租户设置 app.tenant_id，
    # 否则 UPDATE 会静默命中 0 行（与旧迁移 a3f1c9d2b7e4 同口径）。
    bind = op.get_bind()
    tenant_ids = bind.execute(sa.text("SELECT id FROM tenant")).scalars().all()
    for tenant_id in tenant_ids:
        bind.execute(
            sa.text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": tenant_id},
        )
        bind.execute(
            sa.text(
                "UPDATE project_memory SET title = left(split_part(content, E'\\n', 1), 80) "
                "WHERE title = '' AND tenant_id = :tenant_id"
            ),
            {"tenant_id": tenant_id},
        )
        bind.execute(
            sa.text(
                "UPDATE project_memory SET scope_key = 'profile:project' "
                "WHERE scope_key IS NULL AND tenant_id = :tenant_id "
                "AND source = 'system' AND source_ref->>'kind' = 'project_profile'"
            ),
            {"tenant_id": tenant_id},
        )
    # 清空会话级租户，避免同一次 alembic run 里后续步骤继承租户上下文。
    bind.execute(sa.text("SELECT set_config('app.tenant_id', '', true)"))
    # 校验扩展：先替换分类，再替换来源（旧值都是新值子集，存量数据必然满足）。
    op.drop_constraint("ck_project_memory_category", "project_memory", type_="check")
    op.create_check_constraint(
        "ck_project_memory_category",
        "project_memory",
        "category IN ('fact','decision','exclusion','waiver','preference')",
    )
    op.drop_constraint("ck_project_memory_source", "project_memory", type_="check")
    op.create_check_constraint(
        "ck_project_memory_source",
        "project_memory",
        "source IN ('system','human','ai','question','candidate_reject','closure_review')",
    )
    # 档案唯一索引谓词收窄到 active：被取代的旧档案行让出唯一坑位。
    op.drop_index(_PROFILE_INDEX_NAME, table_name="project_memory")
    op.create_index(
        _PROFILE_INDEX_NAME,
        "project_memory",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text(_PROFILE_INDEX_PREDICATE_V2),
    )
    op.create_index(
        _SCOPE_INDEX_NAME,
        "project_memory",
        ["project_id", "scope_key"],
        unique=False,
        postgresql_where=sa.text(_SCOPE_INDEX_PREDICATE),
    )


def downgrade() -> None:
    op.drop_index(_SCOPE_INDEX_NAME, table_name="project_memory")
    op.drop_index(_PROFILE_INDEX_NAME, table_name="project_memory")
    op.create_index(
        _PROFILE_INDEX_NAME,
        "project_memory",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text(_PROFILE_INDEX_PREDICATE_V1),
    )
    op.drop_constraint("ck_project_memory_source", "project_memory", type_="check")
    op.create_check_constraint(
        "ck_project_memory_source",
        "project_memory",
        "source IN ('system','human','ai','question','candidate_reject')",
    )
    op.drop_constraint("ck_project_memory_category", "project_memory", type_="check")
    op.create_check_constraint(
        "ck_project_memory_category",
        "project_memory",
        "category IN ('fact','decision','preference')",
    )
    op.drop_column("project_memory", "scope_key")
    op.drop_column("project_memory", "title")
