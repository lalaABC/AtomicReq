"""变体 delta 的结构与工时合并：把结构化 delta 应用到不可变原子版本快照上。"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.core.errors import bad_request
from app.models import AtomVersion
from app.services.atom_version_service import version_payload

LIST_FIELDS = {"rules", "exclusions", "acceptance"}
DICT_FIELDS = {"scope", "content", "estimate"}
ALL_FIELDS = {"statement", *LIST_FIELDS, *DICT_FIELDS}
_META_FIELDS = {"modified", "added", "removed", "estimate_delta"}


def _coerce_delta_value(field: str, entry: Any) -> Any:
    if isinstance(entry, dict) and "to" in entry:
        return entry["to"]
    return entry


def _apply_modified(merged: dict[str, Any], delta: dict[str, Any]) -> None:
    modified = delta.get("modified") or {}
    if not isinstance(modified, dict):
        raise bad_request("INVALID_DELTA", "delta.modified must be an object")
    for raw_path, entry in modified.items():
        path = str(raw_path)
        if "[" in path:
            field, index_part = path.split("[", 1)
            index = int(index_part.rstrip("]"))
            if field not in LIST_FIELDS:
                raise bad_request("INVALID_DELTA", f"{field} is not a list field")
            if not isinstance(merged.get(field), list):
                merged[field] = []
            if not (0 <= index < len(merged[field])):
                raise bad_request("INVALID_DELTA", f"{path} is out of range")
            value = _coerce_delta_value(field, entry)
            merged[field][index] = value
        elif path in ALL_FIELDS:
            merged[path] = deepcopy(_coerce_delta_value(path, entry))
        else:
            raise bad_request("INVALID_DELTA", f"Unknown delta field: {path}")


def _apply_added(merged: dict[str, Any], delta: dict[str, Any]) -> None:
    added = delta.get("added") or {}
    if not isinstance(added, dict):
        raise bad_request("INVALID_DELTA", "delta.added must be an object")
    for field, entry in added.items():
        if field not in ALL_FIELDS:
            raise bad_request("INVALID_DELTA", f"Unknown delta field: {field}")
        if field in LIST_FIELDS:
            values = entry if isinstance(entry, list) else [entry]
            if not isinstance(merged.get(field), list):
                merged[field] = []
            merged[field].extend(deepcopy(values))
        elif field in DICT_FIELDS:
            if not isinstance(entry, dict):
                raise bad_request("INVALID_DELTA", f"delta.added.{field} must be an object")
            merged[field].update(deepcopy(entry))
        else:
            merged[field] = deepcopy(entry)


def _apply_removed(merged: dict[str, Any], delta: dict[str, Any]) -> None:
    removed = delta.get("removed") or {}
    if not isinstance(removed, dict):
        raise bad_request("INVALID_DELTA", "delta.removed must be an object")
    for field, entry in removed.items():
        if field not in LIST_FIELDS:
            raise bad_request("INVALID_DELTA", f"{field} is not a list field")
        if not isinstance(merged.get(field), list):
            merged[field] = []
        indices = entry if isinstance(entry, list) else [entry]
        int_indices = [index for index in indices if isinstance(index, int)]
        values = [value for value in indices if not isinstance(value, int)]
        for index in sorted(int_indices, reverse=True):
            if 0 <= index < len(merged[field]):
                merged[field].pop(index)
        for value in values:
            if value in merged[field]:
                merged[field].remove(value)


def _apply_estimate_delta(merged: dict[str, Any], delta: dict[str, Any]) -> None:
    estimate_delta = delta.get("estimate_delta") or {}
    if not isinstance(estimate_delta, dict):
        raise bad_request("INVALID_DELTA", "delta.estimate_delta must be an object")
    estimate = merged.setdefault("estimate", {})
    for key, value in estimate_delta.items():
        if not isinstance(value, (int, float)):
            raise bad_request("INVALID_DELTA", f"estimate_delta.{key} must be numeric")
        estimate[key] = round(float(estimate.get(key, 0)) + float(value), 2)


def merge_delta(base: AtomVersion, delta: dict[str, Any]) -> dict[str, Any]:
    """Apply a reviewable structured delta onto an immutable atom version.

    Supported shape:
      {
        "modified": {"statement": {"from": "...", "to": "..."},
                      "rules[2]": {"from": "...", "to": "..."}},
        "added": {"acceptance": ["..."]},
        "removed": {"exclusions": [0]},
        "estimate_delta": {"backend": 8}
      }
    Also accepts a shorthand: {"statement": "...", "rules": [...]}.
    """
    if not isinstance(delta, dict):
        raise bad_request("INVALID_DELTA", "delta must be an object")

    merged = deepcopy(version_payload(base))

    for field in ALL_FIELDS:
        if field in delta and field not in _META_FIELDS:
            merged[field] = deepcopy(delta[field])

    _apply_modified(merged, delta)
    _apply_added(merged, delta)
    _apply_removed(merged, delta)
    _apply_estimate_delta(merged, delta)
    return merged
