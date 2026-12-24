"""项目记忆的自动沉淀管道：零摩擦把事实写进账本。

四个触发点（调用方已各自完成访问与锁版校验，本模块只负责写记忆与留痕）：
1. 编辑项目属性 → sync_project_profile_memory 取代 profile:project 档案；
2. 答复/修改澄清问题 → upsert_question_memory 写 decision 记忆；
3. 驳回候选功能并勾选「本期不做」→ record_exclusion_memory 写 exclusion 记忆；
4. AI 提交 memory_proposals → create_ai_proposals 落 pending（人工门禁，ADR-0003）。

建项目时的首条档案初始化（initialize_project_memory）也在这里：出生即沉淀。
"""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import Project, ProjectMemory
from app.models.base import utcnow
from app.services import audit_service
from app.services.project_memory_service import (
    AI_PROPOSAL_CATEGORIES,
    MAX_PROPOSALS,
    _clean_scope_key,
    _clean_text,
    _clean_title,
    upsert_scoped_memory,
)

# 部分唯一索引 uq_project_memory_profile 的谓词；模型、迁移与服务三处必须一致。
_PROFILE_INDEX_WHERE = (
    "status = 'active' AND source = 'system' AND source_ref->>'kind' = 'project_profile'"
)


def _short_digest(value: str, length: int = 12) -> str:
    return hashlib.sha256(value.strip().casefold().encode("utf-8")).hexdigest()[:length]


def question_scope_key(question: str) -> str:
    """同一问题反复确认走同一槽位：答案更新即取代旧决策。"""
    return f"question:{_short_digest(question)}"


def project_profile_content(project: Project) -> str:
    """项目档案的完整内容：名称 / 行业 / 适用终端 / 技术栈 / 业务描述。"""
    industry = (project.industry or "").strip()
    lines = [f"项目名称：{(project.name or '').strip()}"]
    if industry:
        lines.append(f"所属行业：{industry}")
    endpoints = [item.strip() for item in (project.endpoints or []) if str(item).strip()]
    if endpoints:
        lines.append(f"适用终端与业务端：{' / '.join(endpoints)}")
    tech = [item.strip() for item in (project.tech_stack or []) if str(item).strip()]
    if tech:
        lines.append(f"技术栈：{' + '.join(tech)}")
    brief = (project.initial_brief or "").strip()
    if brief:
        lines.append(f"业务描述：{brief}")
    return "\n".join(lines)


def initialize_project_memory(
    session: Session, actor: Actor, project: Project
) -> ProjectMemory | None:
    """幂等初始化：该项目已有任何一行记忆就直接返回。

    与项目创建共用同一事务；不在此处 commit。唯一性由数据库的部分唯一索引
    uq_project_memory_profile 兜底，并发请求不会各写一条；不依赖先查后插，也不需要行锁。
    """
    existing = session.exec(
        select(ProjectMemory)
        .where(
            ProjectMemory.tenant_id == actor.tenant_id,
            ProjectMemory.project_id == project.id,
        )
        .limit(1)
    ).first()
    if existing is not None:
        return None
    content = project_profile_content(project)
    memory = ProjectMemory(
        tenant_id=actor.tenant_id,
        project_id=project.id,
        category="fact",
        content=content,
        title=_clean_title(None, fallback=f"项目档案：{project.name}"),
        scope_key="profile:project",
        status="active",
        source="system",
        source_ref={"kind": "project_profile"},
        confirmed_by=actor.id,
        confirmed_at=utcnow(),
    )
    statement = (
        pg_insert(ProjectMemory)
        .values(
            id=memory.id,
            tenant_id=memory.tenant_id,
            project_id=memory.project_id,
            category=memory.category,
            content=memory.content,
            status=memory.status,
            source=memory.source,
            source_ref=memory.source_ref,
            supersedes_id=memory.supersedes_id,
            title=memory.title,
            scope_key=memory.scope_key,
            proposed_by=memory.proposed_by,
            confirmed_by=memory.confirmed_by,
            confirmed_at=memory.confirmed_at,
            created_at=memory.created_at,
            updated_at=memory.updated_at,
        )
        .on_conflict_do_nothing(
            index_elements=["project_id"],
            index_where=text(_PROFILE_INDEX_WHERE),
        )
        .returning(col(ProjectMemory.id))
    )
    if session.exec(statement).first() is None:
        return None
    audit_service.record(
        session,
        actor,
        object_type="project_memory",
        object_id=memory.id,
        action="initialized",
        after={"project_id": project.id, "content": memory.content},
    )
    return memory


def sync_project_profile_memory(
    session: Session, actor: Actor, project: Project
) -> ProjectMemory | None:
    """编辑项目属性后同步档案：内容没变化就不产生新版本，避免链条空转。"""
    content = project_profile_content(project)
    title = _clean_title(None, fallback=f"项目档案：{project.name}")
    current = session.exec(
        select(ProjectMemory)
        .where(
            ProjectMemory.tenant_id == actor.tenant_id,
            ProjectMemory.project_id == project.id,
            ProjectMemory.scope_key == "profile:project",
            ProjectMemory.status == "active",
        )
        .limit(1)
    ).first()
    if current is not None and current.content == content and current.title == title:
        return None
    return upsert_scoped_memory(
        session,
        actor,
        project_id=project.id,
        category="fact",
        content=content,
        title=title,
        scope_key="profile:project",
        source="system",
        source_ref={"kind": "project_profile"},
        status="active",
        confirmed_by=actor.id,
        confirmed_at=utcnow(),
    )


def upsert_question_memory(
    session: Session, actor: Actor, project_id: str, *, question: str, answer: str
) -> ProjectMemory | None:
    """澄清问答答复后沉淀决策：同问题再次确认自动取代旧口径。"""
    clean_question = _clean_text(question)
    clean_answer = _clean_text(answer)
    if not clean_question or not clean_answer:
        return None
    return upsert_scoped_memory(
        session,
        actor,
        project_id=project_id,
        category="decision",
        content=f"问题：{clean_question}\n已确认口径：{clean_answer}",
        title=_clean_title(clean_question),
        scope_key=question_scope_key(clean_question),
        source="question",
        source_ref={"question": clean_question},
        status="active",
        confirmed_by=actor.id,
        confirmed_at=utcnow(),
    )


def record_exclusion_memory(
    session: Session, actor: Actor, project_id: str, *, name: str, note: str | None = None
) -> ProjectMemory:
    """驳回候选功能并勾选「本期明确不做」时写入范围红线。"""
    clean_name = _clean_text(name)
    reason = _clean_text(note)
    content = f"本期明确不做「{clean_name}」。"
    if reason:
        content += f"原因：{reason}"
    return upsert_scoped_memory(
        session,
        actor,
        project_id=project_id,
        category="exclusion",
        content=content,
        title=_clean_title(f"不做：{clean_name}"),
        scope_key=f"exclusion:{_short_digest(clean_name, 8)}",
        source="candidate_reject",
        source_ref={"candidate_name": clean_name},
        status="active",
        confirmed_by=actor.id,
        confirmed_at=utcnow(),
    )


def _proposal_equivalent_key(item: dict[str, Any]) -> str:
    return f"{item.get('category', '')}|{_clean_text(item.get('content')).casefold()}"


def create_ai_proposals(
    session: Session, actor: Actor, project_id: str, *, run_id: str, proposals: Any
) -> list[dict[str, Any]]:
    """AI 记忆提议落库：一律 pending，等人工确认；内容等价的重复提议直接跳过。

    已有 active 或 pending 的同内容条目时不重复提议；AI 不能自封 waiver（豁免
    只能由人工在质检里拍板）。
    """
    if not isinstance(proposals, list):
        return []
    existing_keys: set[str] = set()
    rows = session.exec(
        select(ProjectMemory).where(
            ProjectMemory.tenant_id == actor.tenant_id,
            ProjectMemory.project_id == project_id,
            col(ProjectMemory.status).in_(("active", "pending")),
        )
    ).all()
    for row in rows:
        existing_keys.add(f"{row.category}|{row.content.strip().casefold()}")
    created: list[dict[str, Any]] = []
    for raw in proposals[:MAX_PROPOSALS]:
        if not isinstance(raw, dict):
            continue
        try:
            category = _clean_text(raw.get("category"))
            if category not in AI_PROPOSAL_CATEGORIES:
                continue
            content = _clean_text(raw.get("content"))
            if not content:
                continue
            key = f"{category}|{content.casefold()}"
            if key in existing_keys:
                continue
            row = upsert_scoped_memory(
                session,
                actor,
                project_id=project_id,
                category=category,
                content=content,
                title=_clean_title(raw.get("title"), fallback=content.splitlines()[0]),
                scope_key=_clean_scope_key(raw.get("scope_key")),
                source="ai",
                source_ref={"run_id": run_id},
                status="pending",
                proposed_by=actor.user_id,
                supersede=False,
            )
            existing_keys.add(key)
            created.append({"id": row.id, "category": category, "title": row.title})
        except Exception:
            # 单条提议格式不佳只跳过该条，绝不拖垮整轮装配落库。
            continue
    return created
