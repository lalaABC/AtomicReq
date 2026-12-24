"""项目记忆的分层目录汇编器（L0 常驻红线 + L1 全量目录 + L2 按需全文）。

三个纯只读服务函数，严格按 tenant_id + project_id 隔离，只读 status='active'。
**严禁对记忆内容做固定字数截断**：L1 目录只放紧凑索引字段（中大型项目上百条
记忆也能无损完整进目录），L2 召回返回完整原文，由调用方的整体窗口预算兜底。

- build_memory_catalog：L0（档案 + 范围红线 + 已知悉豁免）与 L1 全量目录；
- read_project_memories：按 ids / scope_keys / categories / query 召回完整原文；
- select_relevant_memories：按当前模块/需求关键词自动匹配相关全文（始终附带
  全部 L0 exclusion + waiver）。
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.models import ProjectMemory
from app.services.tokenizer import query_tokens

# L1 目录的分组顺序：红线最前，其次决策、豁免，最后事实与偏好。
CATEGORY_ORDER: tuple[str, ...] = ("exclusion", "decision", "waiver", "fact", "preference")
CATEGORIES = frozenset(CATEGORY_ORDER)

# 单次 L2 召回的条数上限（工具协议最大 20）。
MAX_READ_LIMIT = 20
DEFAULT_READ_LIMIT = 10


def _active_rows(session: Session, tenant_id: str, project_id: str) -> list[ProjectMemory]:
    return list(
        session.exec(
            select(ProjectMemory)
            .where(
                ProjectMemory.tenant_id == tenant_id,
                ProjectMemory.project_id == project_id,
                ProjectMemory.status == "active",
            )
            .order_by(col(ProjectMemory.created_at).asc(), col(ProjectMemory.id).asc())
        ).all()
    )


def _pending_count(session: Session, tenant_id: str, project_id: str) -> int:
    return len(
        session.exec(
            select(ProjectMemory.id).where(
                ProjectMemory.tenant_id == tenant_id,
                ProjectMemory.project_id == project_id,
                ProjectMemory.status == "pending",
            )
        ).all()
    )


def _memory_stats(rows: list[ProjectMemory], pending: int) -> dict[str, Any]:
    by_category: dict[str, int] = {}
    for row in rows:
        by_category[row.category] = by_category.get(row.category, 0) + 1
    return {
        "total_active": len(rows),
        "total_pending": pending,
        "by_category": {name: by_category[name] for name in CATEGORY_ORDER if name in by_category},
    }


def _waiver_fingerprint(row: ProjectMemory) -> str | None:
    ref = row.source_ref if isinstance(row.source_ref, dict) else {}
    value = ref.get("issue_fingerprint")
    return str(value) if value else None


def build_memory_catalog(session: Session, tenant_id: str, project_id: str) -> dict[str, Any]:
    """L0 常驻红线 + L1 全量目录（绝不截断条数，只压缩单条字段）。"""
    rows = _active_rows(session, tenant_id, project_id)
    profile: dict[str, Any] | None = None
    exclusions: list[dict[str, Any]] = []
    waivers: list[dict[str, Any]] = []
    directory: list[dict[str, Any]] = []
    for row in rows:
        if profile is None and row.scope_key == "profile:project" and row.category == "fact":
            profile = {"id": row.id, "title": row.title, "content": row.content}
        if row.category == "exclusion":
            exclusions.append(
                {
                    "id": row.id,
                    "scope_key": row.scope_key,
                    "title": row.title,
                    "content": row.content,
                }
            )
        if row.category == "waiver":
            waivers.append(
                {
                    "id": row.id,
                    "scope_key": row.scope_key,
                    "title": row.title,
                    "issue_fingerprint": _waiver_fingerprint(row),
                    "content": row.content,
                }
            )
        directory.append(
            {
                "id": row.id,
                "category": row.category,
                "scope_key": row.scope_key,
                "title": row.title,
                "source": row.source,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            }
        )
    directory.sort(key=lambda item: CATEGORY_ORDER.index(item["category"]))
    return {
        "l0_pinned": {"profile": profile, "exclusions": exclusions, "waivers": waivers},
        "l1_directory": directory,
        "stats": _memory_stats(rows, _pending_count(session, tenant_id, project_id)),
    }


def _matches_categories(row: ProjectMemory, categories: list[str] | None) -> bool:
    if not categories:
        return True
    return row.category in set(categories) & CATEGORIES


def _match_score(row: ProjectMemory, q_tokens: list[str], query: str) -> int:
    haystack = f"{row.title}\n{row.scope_key or ''}\n{row.content}".casefold()
    score = 4 if query and query in haystack else 0
    tokens = set(query_tokens(haystack))
    return score + sum(1 for token in q_tokens if token in tokens or token in haystack)


def read_project_memories(
    session: Session,
    tenant_id: str,
    project_id: str,
    *,
    ids: list[str] | None = None,
    scope_keys: list[str] | None = None,
    categories: list[str] | None = None,
    query: str | None = None,
    limit: int = DEFAULT_READ_LIMIT,
) -> dict[str, Any]:
    """L2 按需全文召回：返回命中条目的完整原文，绝不截断正文。"""
    rows = _active_rows(session, tenant_id, project_id)
    wanted_ids = {str(item).strip() for item in (ids or []) if str(item).strip()}
    wanted_keys = {str(item).strip() for item in (scope_keys or []) if str(item).strip()}
    if wanted_ids:
        rows = [row for row in rows if row.id in wanted_ids]
    if wanted_keys:
        rows = [row for row in rows if row.scope_key in wanted_keys]
    rows = [row for row in rows if _matches_categories(row, categories)]
    clean_query = str(query or "").strip()
    if clean_query:
        folded = clean_query.casefold()
        q_tokens = query_tokens(folded)
        scored = [
            (_match_score(row, q_tokens, folded), index, row) for index, row in enumerate(rows)
        ]
        hits = sorted(
            (item for item in scored if item[0] > 0), key=lambda item: (-item[0], item[1])
        )
        rows = [row for _, _, row in hits]
    else:
        rows = list(reversed(rows))
    total_matched = len(rows)
    try:
        resolved_limit = max(1, min(MAX_READ_LIMIT, int(limit)))
    except (TypeError, ValueError):
        resolved_limit = DEFAULT_READ_LIMIT
    page = rows[:resolved_limit]
    items = [
        {
            "id": row.id,
            "category": row.category,
            "scope_key": row.scope_key,
            "title": row.title,
            "content": row.content,
            "source": row.source,
            "source_ref": row.source_ref if isinstance(row.source_ref, dict) else {},
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
        for row in page
    ]
    return {"items": items, "total_matched": total_matched, "has_more": total_matched > len(items)}


def select_relevant_memories(
    session: Session,
    tenant_id: str,
    project_id: str,
    *,
    keywords: list[str],
    limit: int = 30,
) -> list[dict[str, Any]]:
    """按当前模块/需求关键词自动匹配 L2 相关全文；L0 红线与豁免永远全量附带。"""
    rows = _active_rows(session, tenant_id, project_id)
    # 关键词切词后逐词命中：需求名/模块/描述里的业务词与记忆正文对得上就算关联。
    words = [word for keyword in keywords for word in query_tokens(str(keyword or "").casefold())]
    words = list(dict.fromkeys(word for word in words if len(word) >= 2))
    relevant: list[tuple[int, ProjectMemory]] = []
    for row in rows:
        if row.category not in {"exclusion", "waiver", "decision", "preference"}:
            continue
        haystack = f"{row.title}\n{row.scope_key or ''}\n{row.content}".casefold()
        score = sum(1 for word in words if word in haystack)
        if score <= 0:
            continue
        relevant.append((score, row))
    relevant.sort(key=lambda pair: (-pair[0], pair[1].created_at))
    matched = [
        {
            "id": row.id,
            "category": row.category,
            "scope_key": row.scope_key,
            "title": row.title,
            "content": row.content,
            "source": row.source,
            "match_score": score,
        }
        for score, row in relevant[: max(1, int(limit))]
    ]
    seen_ids = {item["id"] for item in matched}
    # L0 范围红线与已知悉豁免无条件全量附带，排在命中结果最前（若尚未按关键词命中）。
    pinned: list[dict[str, Any]] = []
    for row in rows:
        if row.id in seen_ids or row.category not in {"exclusion", "waiver"}:
            continue
        pinned.append(
            {
                "id": row.id,
                "category": row.category,
                "scope_key": row.scope_key,
                "title": row.title,
                "content": row.content,
                "source": row.source,
                "match_score": 0,
            }
        )
        seen_ids.add(row.id)
    return pinned + matched


def _actor_rows(session: Session, actor: Any, project_id: str) -> tuple[Any, list[ProjectMemory]]:
    """按 actor 访问校验后返回项目与全部记忆行（新的在前）。"""
    # 局部导入：project 包在初始化时会反向加载 project_memory_service，顶层导入成环。
    from app.services.project.access import require_project_access

    project = require_project_access(session, project_id, actor)
    rows = list(
        session.exec(
            select(ProjectMemory)
            .where(
                ProjectMemory.tenant_id == actor.tenant_id,
                ProjectMemory.project_id == project.id,
            )
            .order_by(col(ProjectMemory.created_at).desc(), col(ProjectMemory.id).desc())
        ).all()
    )
    return project, rows


def list_memories(
    session: Session,
    actor: Any,
    project_id: str,
    *,
    status: str = "active",
    category: str | None = None,
) -> dict[str, Any]:
    """记忆列表（新的在前）+ 全表口径统计（含待确认数，供顶栏徽标）。"""
    _, rows = _actor_rows(session, actor, project_id)
    if status != "all":
        rows = [row for row in rows if row.status == status]
    if category:
        rows = [row for row in rows if row.category == category]
    active = [row for row in rows if row.status == "active"]
    pending = sum(1 for row in rows if row.status == "pending")
    stats = _memory_stats(active, pending)
    stats["pending_count"] = pending
    items = [
        {
            "id": row.id,
            "category": row.category,
            "title": row.title,
            "content": row.content,
            "scope_key": row.scope_key,
            "status": row.status,
            "source": row.source,
            "source_ref": row.source_ref if isinstance(row.source_ref, dict) else {},
            "supersedes_id": row.supersedes_id,
            "proposed_by": row.proposed_by,
            "confirmed_at": row.confirmed_at,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }
        for row in rows
    ]
    return {"items": items, "stats": stats}


def get_catalog(session: Session, actor: Any, project_id: str) -> dict[str, Any]:
    """L0 + L1 分层目录（调试与前端预览），带访问校验。"""
    project, _ = _actor_rows(session, actor, project_id)
    return build_memory_catalog(session, actor.tenant_id, project.id)


def read_memories(session: Session, actor: Any, project_id: str, **filters: Any) -> dict[str, Any]:
    """L2 按需全文召回（路由与只读工具共用同一入口），带访问校验。"""
    project, _ = _actor_rows(session, actor, project_id)
    return read_project_memories(session, actor.tenant_id, project.id, **filters)
