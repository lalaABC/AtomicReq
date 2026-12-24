"""Validation of closure review scope size and JSON shape."""

from typing import Any

_MAX_REQUIREMENTS = 200
_MAX_OTHER_ITEMS = 100
_MAX_OBJECT_KEYS = 80
_MAX_DEPTH = 6
_STRING_LIMITS = {"id": 200, "name": 500, "title": 500}
_DEFAULT_STRING_LIMIT = 8000


def _walk_items(value: Any, depth: int, key: str) -> str | None:
    limit = _MAX_REQUIREMENTS if key == "requirements" else _MAX_OTHER_ITEMS
    if len(value) > limit:
        return f"字段“{key}”包含 {len(value)} 项，超过单次上限 {limit} 项"
    for item in value:
        error = walk_scope(item, depth + 1, key)
        if error:
            return error
    return None


def _walk_object(value: Any, depth: int, key: str) -> str | None:
    if len(value) > _MAX_OBJECT_KEYS:
        return f"字段“{key}”包含 {len(value)} 个键，超过单次上限 {_MAX_OBJECT_KEYS} 个"
    for child_key, child in value.items():
        error = walk_scope(child, depth + 1, str(child_key))
        if error:
            return error
    return None


def walk_scope(value: Any, depth: int, key: str) -> str | None:
    if depth > _MAX_DEPTH:
        return f"字段“{key or 'scope'}”嵌套超过 {_MAX_DEPTH} 层"
    if isinstance(value, str):
        limit = _STRING_LIMITS.get(key, _DEFAULT_STRING_LIMIT)
        if len(value) > limit:
            return f"字段“{key}”长度 {len(value)} 字符，超过单次上限 {limit} 字符"
        return None
    if value is None or isinstance(value, (bool, int, float)):
        return None
    if isinstance(value, (list, tuple)):
        return _walk_items(value, depth, key)
    if isinstance(value, dict):
        return _walk_object(value, depth, key)
    return f"字段“{key}”不是可审核的 JSON 值"
