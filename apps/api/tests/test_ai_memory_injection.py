"""AI 链路的记忆注入与 read_project_memories 工具契约测试。

覆盖：工具完整召回（3000 字长文不截断）、跨项目隔离、payload 注入紧凑目录、
AI 提议落 pending 与内容去重、AI 无法自封豁免。
"""

from __future__ import annotations

from app.core.actor import Actor
from app.core.config import settings
from app.core.db import engine
from app.models import AppUser, Project, ProjectMemory
from app.services import ai_requirement_tools, project_memory_pipeline, project_memory_service
from sqlmodel import Session, col, select
from sqlmodel import Session as _Session  # noqa: F401  (保持与现有测试一致的导入风格)


def _admin_actor() -> Actor:
    with Session(engine) as session:
        user = session.exec(select(AppUser).where(AppUser.email == settings.FIRST_SUPERUSER)).one()
        return Actor(user_id=user.id, tenant_id=user.tenant_id, role="admin")


def _project(client, code: str) -> str:
    return client.post("/api/v1/projects", json={"code": code, "name": f"{code} 项目"}).json()["id"]


def _memory(session: Session, tenant_id: str, project_id: str, **kwargs) -> ProjectMemory:
    row = ProjectMemory(tenant_id=tenant_id, project_id=project_id, **kwargs)
    session.add(row)
    session.commit()
    session.refresh(row)
    # 提交后立刻结束事务，避免连接带着事务回到连接池、卡住下一个用例的建表。
    session.commit()
    return row


def test_read_project_memories_tool_returns_full_long_content(client):
    """3000 字长口径的完整原文必须一字不少地召回（严禁固定字数截断）。"""
    project_id = _project(client, "P-MEM-TOOL")
    long_content = "线下特批不走线上审批流。" + "详细口径说明" * 500
    with Session(engine) as session:
        actor = _admin_actor()
        _memory(
            session,
            actor.tenant_id,
            project_id,
            category="decision",
            content=long_content,
            title="特批口径",
            scope_key="topic:special-approval",
            status="active",
            source="human",
        )
        _memory(
            session,
            actor.tenant_id,
            project_id,
            category="exclusion",
            content="本期明确不做「微信小程序分享」。",
            title="不做：小程序分享",
            scope_key="exclusion:share",
            status="active",
            source="human",
        )

        data = ai_requirement_tools.execute_tool(
            session, actor, project_id, "read_project_memories", {"query": "特批"}
        )
        data_all = ai_requirement_tools.execute_tool(
            session, actor, project_id, "read_project_memories", {}
        )
    assert data["total_matched"] == 1
    item = data["items"][0]
    assert item["content"] == long_content
    assert len(item["content"]) == len(long_content)
    assert "truncated" not in data
    # 项目创建时还写了一条系统档案（profile:project）。
    assert data_all["total_matched"] == 3
    assert {row["category"] for row in data_all["items"]} == {"decision", "exclusion", "fact"}


def test_read_project_memories_tool_filters_and_limits(client):
    project_id = _project(client, "P-MEM-TOOL-FILTER")
    with Session(engine) as session:
        actor = _admin_actor()
        for index in range(5):
            _memory(
                session,
                actor.tenant_id,
                project_id,
                category="fact",
                content=f"事实 {index}",
                title=f"事实 {index}",
                status="active",
                source="human",
            )
        data = ai_requirement_tools.execute_tool(
            session,
            actor,
            project_id,
            "read_project_memories",
            {"categories": ["exclusion"], "limit": 3},
        )
        assert data["total_matched"] == 0
        data = ai_requirement_tools.execute_tool(
            session, actor, project_id, "read_project_memories", {"limit": 3}
        )
        # 建项目即写 1 条系统档案（profile:project），加 5 条事实共 6 条。
        assert data["total_matched"] == 6
        assert len(data["items"]) == 3
        assert data["has_more"] is True
        # 非法类别与超限 limit 都被安全收敛。
        data = ai_requirement_tools.execute_tool(
            session,
            actor,
            project_id,
            "read_project_memories",
            {"categories": ["waiver", "邪门类别"], "limit": 999},
        )
        assert data["total_matched"] == 0


def test_read_project_memories_tool_is_project_scoped(client):
    """同租户另一个项目的记忆严禁出现在召回结果里。"""
    project_a = _project(client, "P-MEM-SCOPE-A")
    project_b = _project(client, "P-MEM-SCOPE-B")
    with Session(engine) as session:
        actor = _admin_actor()
        _memory(
            session,
            actor.tenant_id,
            project_a,
            category="decision",
            content="A 项目专属决策",
            title="A 决策",
            status="active",
            source="human",
        )
        data_a = ai_requirement_tools.execute_tool(
            session, actor, project_a, "read_project_memories", {}
        )
        data_b = ai_requirement_tools.execute_tool(
            session, actor, project_b, "read_project_memories", {}
        )
    # A：1 条决策 + 1 条系统档案；B：只有自己的系统档案，A 的决策不可见。
    assert data_a["total_matched"] == 2
    assert data_b["total_matched"] == 1
    assert all(row["scope_key"] == "profile:project" for row in data_b["items"])


def test_chat_payload_injects_compact_catalog(client):
    """初始 payload 只带 L0 + L1 紧凑目录：有索引无正文，靠工具按需拉全文。"""
    from app.schemas.capability import AssemblyChatRequest
    from app.services.ai_requirement_service import build_chat_agent_payload

    project_id = _project(client, "P-MEM-PAYLOAD")
    with Session(engine) as session:
        actor = _admin_actor()
        project = session.get(Project, project_id)
        assert project is not None
        for index in range(3):
            project_memory_service.upsert_scoped_memory(
                session,
                actor,
                project_id=project.id,
                category="decision",
                content=f"决策 {index} 的完整长口径" * 10,
                title=f"决策 {index}",
                scope_key=f"topic:d{index}",
                source="human",
                status="active",
            )
        payload = build_chat_agent_payload(
            session, actor, project, AssemblyChatRequest(project_id=project.id, message="继续聊")
        )
    catalog = payload["memory_catalog"]
    # 3 条决策 + 1 条建项目时的系统档案。
    assert len(catalog["l1_directory"]) == 4
    assert all("content" not in row for row in catalog["l1_directory"])
    decision_titles = {
        row["title"] for row in catalog["l1_directory"] if row["category"] == "decision"
    }
    assert decision_titles == {"决策 0", "决策 1", "决策 2"}
    assert any(row["scope_key"] == "profile:project" for row in catalog["l1_directory"])
    assert catalog["stats"]["total_active"] == 4


def test_ai_proposals_are_pending_deduped_and_waiver_proof(client):
    """AI 提议一律 pending、内容等价去重、且无法自封豁免（人工门禁）。"""
    project_id = _project(client, "P-MEM-PROPOSAL")
    with Session(engine) as session:
        actor = _admin_actor()
        created = project_memory_pipeline.create_ai_proposals(
            session,
            actor,
            project_id,
            run_id="run_p1",
            proposals=[
                {
                    "category": "exclusion",
                    "scope_key": "exclusion:share",
                    "title": "不做小程序分享",
                    "content": "本期明确不做「微信小程序分享」。",
                },
                {  # 内容等价的重复提议：跳过
                    "category": "exclusion",
                    "title": "不做小程序分享（重复）",
                    "content": "本期明确不做「微信小程序分享」。",
                },
                {  # AI 不能自封豁免：跳过
                    "category": "waiver",
                    "title": "自封豁免",
                    "content": "这个问题客户认了。",
                },
                {  # 缺内容：跳过
                    "category": "decision",
                    "title": "空口径",
                    "content": "   ",
                },
                {
                    "category": "decision",
                    "title": "结算口径",
                    "content": "对账周期为自然月，次月 5 日出账。",
                },
            ],
        )
        assert len(created) == 2
        rows = list(
            session.exec(
                select(ProjectMemory).where(col(ProjectMemory.project_id) == project_id)
            ).all()
        )
        ai_rows = [row for row in rows if row.source == "ai"]
        assert all(row.status == "pending" for row in ai_rows)
        assert all(row.source_ref.get("run_id") == "run_p1" for row in ai_rows)
        assert {row.category for row in ai_rows} == {"exclusion", "decision"}
        # 建项目时的系统档案是 active 的，不属于 AI 提议。
        assert any(row.source == "system" and row.status == "active" for row in rows)
        # pending 提议不进任何生效目录：L0/L1 只认 active。
        catalog = __import__(
            "app.services.project_memory_catalog", fromlist=["build_memory_catalog"]
        ).build_memory_catalog(session, actor.tenant_id, project_id)
        # 生效目录里只有建项目时的系统档案；AI 提议全部停留在 pending。
        assert catalog["stats"]["total_active"] == 1
        assert [row["scope_key"] for row in catalog["l1_directory"]] == ["profile:project"]
        assert catalog["stats"]["total_pending"] == 2
