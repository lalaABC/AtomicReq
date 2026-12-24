"""需求装配智能体的受控只读工具：由 Python 服务层代模型执行。

工具在当前请求的 Session + actor 下执行，租户隔离沿用 ai_requirement_service
的既有口径：只返回启用资产，不返回未发布草稿，不返回已撤回规则原文。
结果按字符上限裁剪，防止上下文爆炸。

协议（双向 NDJSON，复用 requirement-cli.js 的 stdin/stdout 管道）：
- Node 侧模型调用工具时向 stdout 写：{"type":"tool_request","id":..,"name":..,"args":{..}}
- Python 执行后向 stdin 写回：{"type":"tool_response","id":..,"ok":true,"data":..}
"""

from __future__ import annotations

from typing import Any, Literal

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import Atom, AtomDependency, AtomVersion, IndustrySolution, ModuleVariant
from app.services import search_service
from app.services.ai_requirement_memory_tool import read_memories_tool
from app.services.ai_requirement_project_scope import inspect_project_scope
from app.services.ai_requirement_tool_clip import (
    MAX_TOOL_RESULT_CHARS,
    TRUNCATION_MARK,
    clip_tool_result,
)
from app.services.ai_requirement_tool_details import get_asset_detail
from app.services.ai_requirement_tool_summary import (
    module_summaries,
    solution_summaries,
)
from app.services.common import round_hours
from app.services.tokenizer import query_tokens

__all__ = [
    "MAX_TOOL_RESULT_CHARS",
    "READ_ONLY_TOOL_NAMES",
    "TRUNCATION_MARK",
    "execute_tool",
    "get_asset_detail",
    "get_atom_dependencies",
    "search_standard_assets",
]

# get_atom_dependencies 的输入上限。
MAX_DEPENDENCY_CODES = 10

# 五个只读工具名（协议层与 Python 分发共用一份名单）。
READ_ONLY_TOOL_NAMES = (
    "search_standard_assets",
    "get_asset_detail",
    "get_atom_dependencies",
    "inspect_project_scope",
    "read_project_memories",
)


_Tier = Literal["solution", "module", "atom", "all"]


def _parse_tier(value: Any) -> _Tier:
    raw = str(value or "").strip().lower()
    return raw if raw in ("solution", "module", "atom", "all") else "all"


def _parse_limit(value: Any) -> int:
    try:
        return max(1, min(15, int(value)))
    except (TypeError, ValueError):
        return 10


def _short(text: Any, limit: int = 120) -> str:
    return str(text or "").strip()[:limit]


def _atom_hours(estimate: Any) -> float:
    est = estimate if isinstance(estimate, dict) else {}
    return round_hours(
        sum(
            float(v)
            for v in est.values()
            if isinstance(v, (int, float)) and not isinstance(v, bool)
        )
    )


def _match_score(q_tokens: list[str], query: str, haystack: str) -> int:
    """切词命中打分：整句命中加权，再按词交集计数（L1/L2 与 L3 同一分词入口）。"""
    if not query:
        return 1
    text = haystack.casefold()
    score = 4 if query in text else 0
    text_tokens = set(query_tokens(text))
    return score + sum(1 for token in q_tokens if token in text_tokens or token in text)


def _rank(q_tokens: list[str], query: str, rows: list[Any], haystack, limit: int) -> list[Any]:
    scored = [
        (_match_score(q_tokens, query, haystack(row)), index, row) for index, row in enumerate(rows)
    ]
    scored = [item for item in scored if item[0] > 0]
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [row for _, _, row in scored[:limit]]


def search_standard_assets(
    session: Session, actor: Actor, *, query: Any, tier: Any = "all", limit: Any = 10
) -> dict[str, Any]:
    """检索公司标准资产（L1 行业方案 / L2 模块变体 / L3 标准功能），不含草稿。"""
    resolved_tier = _parse_tier(tier)
    resolved_limit = _parse_limit(limit)
    q = str(query or "").strip()
    q_tokens = query_tokens(q.casefold())
    solutions: list[dict[str, Any]] = []
    modules: list[dict[str, Any]] = []
    atoms: list[dict[str, Any]] = []

    if resolved_tier in ("solution", "all"):
        slim = _slim_solutions(session, actor)
        ranked = _rank(
            q_tokens,
            q.casefold(),
            slim,
            lambda r: (
                f"{r['code']} {r['name']} {r.get('industry_name') or ''} "
                f"{r.get('description') or ''}"
            ),
            resolved_limit,
        )
        summaries = solution_summaries(session, actor.tenant_id, [row["id"] for row in ranked])
        for row in ranked:
            stats = summaries.get(row["id"], {})
            solutions.append(
                {
                    "code": row["code"],
                    "name": row["name"],
                    "industry_name": row.get("industry_name"),
                    "description": _short(row.get("description"), 90),
                    "module_count": stats.get("module_count", 0),
                    "item_count": stats.get("item_count", 0),
                    "total_hours": stats.get("total_hours", 0.0),
                }
            )

    if resolved_tier in ("module", "all"):
        slim = _slim_modules(session, actor)
        ranked = _rank(
            q_tokens,
            q.casefold(),
            slim,
            lambda r: f"{r['code']} {r['name']} {r.get('diff_note') or ''}",
            resolved_limit,
        )
        stats_by_id = module_summaries(session, actor.tenant_id, [row["id"] for row in ranked])
        for row in ranked:
            stats = stats_by_id.get(row["id"], {})
            modules.append(
                {
                    "code": row["code"],
                    "name": row["name"],
                    "diff_note": _short(row.get("diff_note"), 90),
                    "item_count": stats.get("item_count", 0),
                    "total_hours": stats.get("total_hours", 0.0),
                }
            )

    if resolved_tier in ("atom", "all"):
        _, hits, _ = search_service.search(
            session,
            tenant_id=actor.tenant_id,
            q=q,
            limit=resolved_limit * 3,
            include_drafts=False,
        )
        atoms = _published_atom_hits(session, actor, hits, resolved_limit)
    return {"solutions": solutions, "modules": modules, "atoms": atoms}


def _slim_solutions(session: Session, actor: Actor) -> list[dict[str, Any]]:
    rows = session.exec(
        select(IndustrySolution).where(
            IndustrySolution.tenant_id == actor.tenant_id,
            IndustrySolution.status == "active",
        )
    ).all()
    return [
        {
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "industry_name": row.industry_name,
            "description": row.description,
        }
        for row in rows
    ]


def _slim_modules(session: Session, actor: Actor) -> list[dict[str, Any]]:
    rows = session.exec(
        select(ModuleVariant).where(
            ModuleVariant.tenant_id == actor.tenant_id,
            ModuleVariant.status == "active",
        )
    ).all()
    return [
        {
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "diff_note": row.diff_note,
        }
        for row in rows
    ]


def _published_atom_hits(
    session: Session, actor: Actor, hits: list[dict[str, Any]], limit: int
) -> list[dict[str, Any]]:
    """L3 命中终检：只保留已发布原子 + 已发布版本，正文与工时都取已发布版本。

    与 get_asset_detail(tier=atom) 同口径：已弃用原子一律排除。
    """
    if not hits:
        return []
    atom_ids = {hit["atom_id"] for hit in hits}
    version_ids = {hit["version_id"] for hit in hits if hit.get("version_id")}
    published_atoms = set(
        session.exec(
            select(Atom.id).where(
                Atom.tenant_id == actor.tenant_id,
                Atom.status == "published",
                col(Atom.id).in_(atom_ids),
            )
        ).all()
    )
    published_versions = {
        row.id: row
        for row in session.exec(
            select(AtomVersion).where(
                AtomVersion.tenant_id == actor.tenant_id,
                AtomVersion.status == "published",
                col(AtomVersion.id).in_(version_ids),
            )
        ).all()
    }
    atoms: list[dict[str, Any]] = []
    for hit in hits:
        if hit["atom_id"] not in published_atoms:
            continue
        version = published_versions.get(hit.get("version_id") or "")
        if version is None:
            continue
        atoms.append(
            {
                "code": hit["code"],
                "name": hit["name"],
                "module_path": hit.get("module_path"),
                "hours": _atom_hours(version.estimate),
                "summary": _short(version.statement, 90),
            }
        )
        if len(atoms) >= limit:
            break
    return atoms


def get_atom_dependencies(session: Session, actor: Actor, *, atom_codes: Any) -> dict[str, Any]:
    """查询标准功能之间的直接依赖关系（必要/推荐/互斥等，含依据）。

    源与目标原子都只认已发布：任一端已弃用，整条依赖边都不返回。
    """
    codes = [
        str(item).strip().upper()
        for item in (atom_codes if isinstance(atom_codes, list) else [])
        if str(item).strip()
    ][:MAX_DEPENDENCY_CODES]
    if not codes:
        return {"dependencies": []}
    atoms = session.exec(
        select(Atom).where(
            Atom.tenant_id == actor.tenant_id,
            col(Atom.code).in_(codes),
            Atom.status == "published",
        )
    ).all()
    current_version_ids = [atom.current_version_id for atom in atoms if atom.current_version_id]
    published_versions = (
        set(
            session.exec(
                select(AtomVersion.id).where(
                    AtomVersion.tenant_id == actor.tenant_id,
                    AtomVersion.status == "published",
                    col(AtomVersion.id).in_(current_version_ids),
                )
            ).all()
        )
        if current_version_ids
        else set()
    )
    version_by_atom = {
        atom.id: atom.current_version_id
        for atom in atoms
        if atom.current_version_id in published_versions
    }
    if not version_by_atom:
        return {"dependencies": []}
    edges = session.exec(
        select(AtomDependency).where(
            col(AtomDependency.source_version_id).in_(list(version_by_atom.values())),
            AtomDependency.status == "active",
        )
    ).all()
    source_by_version = {version_id: atom_id for atom_id, version_id in version_by_atom.items()}
    atom_by_id = {atom.id: atom for atom in atoms}
    target_ids = {edge.target_atom_id for edge in edges}
    targets = {
        row.id: row
        for row in session.exec(
            select(Atom).where(
                Atom.tenant_id == actor.tenant_id,
                col(Atom.id).in_(target_ids),
                Atom.status == "published",
            )
        ).all()
    }
    dependencies = []
    for edge in edges:
        source = atom_by_id.get(source_by_version.get(edge.source_version_id, ""))
        target = targets.get(edge.target_atom_id)
        if source is None or target is None:
            continue
        dependencies.append(
            {
                "from": source.code,
                "to": target.code,
                "to_name": target.name,
                "type": edge.type,
                "condition": _short(edge.condition, 80),
                "strength": edge.strength,
                "rationale": _short(edge.rationale, 120),
            }
        )
    return {"dependencies": dependencies}


def execute_tool(
    session: Session, actor: Actor, project_id: str, name: Any, args: Any
) -> dict[str, Any]:
    """按工具名分发执行只读工具；未知工具或参数错误抛 ValueError。"""
    tool_args = args if isinstance(args, dict) else {}
    tool_name = str(name or "").strip()
    if tool_name == "search_standard_assets":
        data = search_standard_assets(
            session,
            actor,
            query=tool_args.get("query"),
            tier=tool_args.get("tier", "all"),
            limit=tool_args.get("limit", 10),
        )
    elif tool_name == "get_asset_detail":
        data = get_asset_detail(
            session, actor, tier=tool_args.get("tier"), code=tool_args.get("code")
        )
    elif tool_name == "get_atom_dependencies":
        data = get_atom_dependencies(session, actor, atom_codes=tool_args.get("atom_codes"))
    elif tool_name == "inspect_project_scope":
        data = inspect_project_scope(
            session,
            actor,
            project_id,
            query=tool_args.get("query"),
            module_filter=tool_args.get("module_filter"),
            include_pending=tool_args.get("include_pending", True),
        )
    elif tool_name == "read_project_memories":
        return read_memories_tool(session, actor.tenant_id, project_id, tool_args)
    else:
        raise ValueError(f"未知工具：{tool_name}")
    return clip_tool_result(data)
