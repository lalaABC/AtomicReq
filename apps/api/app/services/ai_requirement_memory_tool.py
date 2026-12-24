"""read_project_memories 只读工具：参数清洗、分发执行与宽松裁剪。

与通用只读工具的 1200 字裁剪不同：记忆召回的正文上限放宽到 8000 字，
3000 字的长口径必须一字不少地返回（严禁对项目记忆做固定字数截断）。
"""

from __future__ import annotations

from typing import Any

from app.services.ai_requirement_tool_clip import TRUNCATION_MARK
from app.services.project_memory_catalog import read_project_memories

# 记忆原文的单条上限：远大于通用工具的 1200 字，3000 字长口径完整返回。
MEMORY_CONTENT_LIMIT = 8000

_MEMORY_CATEGORIES = frozenset({"fact", "decision", "exclusion", "waiver", "preference"})


def _str_list(value: Any) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return None


def _parse_memory_limit(value: Any) -> int:
    try:
        return max(1, min(20, int(value)))
    except (TypeError, ValueError):
        return 10


def _truncate_long_strings(value: Any) -> tuple[Any, bool]:
    if isinstance(value, str):
        if len(value) > MEMORY_CONTENT_LIMIT:
            return value[:MEMORY_CONTENT_LIMIT] + TRUNCATION_MARK, True
        return value, False
    if isinstance(value, dict):
        truncated = False
        result: dict[Any, Any] = {}
        for key, child in value.items():
            result[key], child_truncated = _truncate_long_strings(child)
            truncated = truncated or child_truncated
        return result, truncated
    if isinstance(value, list):
        truncated = False
        items: list[Any] = []
        for child in value:
            converted, child_truncated = _truncate_long_strings(child)
            items.append(converted)
            truncated = truncated or child_truncated
        return items, truncated
    return value, False


def clip_memory_result(payload: dict[str, Any]) -> dict[str, Any]:
    """记忆召回结果的宽松裁剪：正文按 8000 字上限（基本不触发），条数由 limit 控制。"""
    converted, truncated = _truncate_long_strings(payload)
    data: dict[str, Any] = converted if isinstance(converted, dict) else payload
    if truncated:
        data["truncated"] = True
    return data


def read_memories_tool(
    session: Any, tenant_id: str, project_id: str, args: dict[str, Any]
) -> dict[str, Any]:
    """按工具协议清洗参数并执行 L2 召回；非法类别与超限 limit 安全收敛。"""
    categories = [
        item for item in (_str_list(args.get("categories")) or []) if item in _MEMORY_CATEGORIES
    ]
    data = read_project_memories(
        session,
        tenant_id,
        project_id,
        ids=_str_list(args.get("ids")),
        scope_keys=_str_list(args.get("scope_keys")),
        categories=categories or None,
        query=str(args.get("query") or "").strip() or None,
        limit=_parse_memory_limit(args.get("limit")),
    )
    return clip_memory_result(data)
