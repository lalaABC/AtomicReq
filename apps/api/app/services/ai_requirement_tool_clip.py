"""只读工具结果的字符预算裁剪。

先递归截断超长字符串并加显式标记，再删除顶层列表尾部；返回体带
truncated / omitted_count，模型能感知结果被裁剪。
"""

from __future__ import annotations

import json
from typing import Any

MAX_TOOL_RESULT_CHARS = 6000
MAX_STRING_CHARS = 1200
TRUNCATION_MARK = "…(已截断)"


def _truncate_strings(value: Any, limit: int) -> tuple[Any, bool]:
    """递归截断超长字符串并加显式标记；返回新值与是否发生截断。"""
    if isinstance(value, str):
        if len(value) > limit:
            return value[:limit] + TRUNCATION_MARK, True
        return value, False
    if isinstance(value, dict):
        truncated = False
        result: dict[Any, Any] = {}
        for key, child in value.items():
            result[key], child_truncated = _truncate_strings(child, limit)
            truncated = truncated or child_truncated
        return result, truncated
    if isinstance(value, list):
        truncated = False
        items: list[Any] = []
        for child in value:
            converted, child_truncated = _truncate_strings(child, limit)
            items.append(converted)
            truncated = truncated or child_truncated
        return items, truncated
    return value, False


def _with_clip_flags(
    payload: dict[str, Any], truncated: bool, omitted_count: int
) -> dict[str, Any]:
    result = dict(payload)
    if truncated or omitted_count:
        result["truncated"] = True
        result["omitted_count"] = omitted_count
    return result


def clip_tool_result(payload: dict[str, Any]) -> dict[str, Any]:
    """先截断超长字符串，再按字符预算删除顶层列表尾部，并标记截断与省略数量。"""
    converted, truncated = _truncate_strings(payload, MAX_STRING_CHARS)
    data: dict[str, Any] = converted if isinstance(converted, dict) else payload
    omitted_count = 0
    while (
        len(json.dumps(_with_clip_flags(data, truncated, omitted_count), ensure_ascii=False))
        > MAX_TOOL_RESULT_CHARS
    ):
        lists = [value for value in data.values() if isinstance(value, list) and value]
        if not lists:
            break
        max(lists, key=len).pop()
        omitted_count += 1
    return _with_clip_flags(data, truncated, omitted_count)
