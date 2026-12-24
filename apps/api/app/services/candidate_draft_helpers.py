from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

_REUSE_PCT_RE = re.compile(r"复用(?:系数|率|比例)[^\d]{0,6}(\d+(?:\.\d+)?)\s*(%|％)?")
_DISCOUNT_RE = re.compile(r"工时[^\d]{0,6}打\s*(\d+(?:\.\d+)?|[一二三四五六七八九十两]+)\s*折")
_HOURS_SET_RE = re.compile(
    r"(?:原项目)?工时[^\d]{0,6}(?:改为|调整为|设为|改成)\s*(\d+(?:\.\d+)?|[一二三四五六七八九十两]+)"
)
_RENAME_RE = re.compile(
    r"(?:改名|重命名|名称改为|名称改成|名称为|标题改为|标题改成|标题为|改成名字)"
    r"(?:为|成)?\s*[「《\"']?([^」》\"',，、。；;\n]+)"
)
_REMOVE_NTH_RE = re.compile(
    r"(?:剔除|删除|删掉|去掉|移除|删)\s*第\s*(\d+|[一二三四五六七八九十两]+)\s*[条项个]"
)
_CN_DIGITS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}


def apply_tweak(
    text: str,
    draft: dict[str, Any],
    default_factor: float,
    sum_hours: Callable[[dict[str, Any] | None], float],
    normalize_type: Callable[..., str],
    calculate_roi: Callable[[float, float], dict[str, float]],
) -> tuple[dict[str, Any], list[str]]:
    draft = dict(draft)
    roi = draft.get("roi")
    existing_roi: dict[str, Any] = roi if isinstance(roi, dict) else {}
    applied: list[str] = []
    reuse_factor, reuse_applied = _apply_reuse(text, existing_roi, default_factor)
    original_hours = (
        float(existing_roi["original_hours"])
        if existing_roi.get("original_hours") is not None
        else sum_hours(draft.get("estimate"))
    )
    if reuse_applied:
        applied.append(reuse_applied)
    original_hours, change = _apply_discount(draft, text, original_hours, sum_hours)
    if change:
        applied.append(change)
    original_hours, change = _apply_hours(text, original_hours)
    if change:
        applied.append(change)
    for change in (_apply_name(draft, text), _apply_remove(draft, text)):
        if change:
            applied.append(change)
    draft["promotion_type"] = normalize_type(draft.get("promotion_type"), strict=False)
    draft["roi"] = calculate_roi(original_hours, reuse_factor)
    draft["last_tweak"] = {"instruction": text, "applied": applied}
    return draft, applied


def _cn_to_number(text: str) -> float | None:
    cleaned = text.strip()
    if not cleaned:
        return None
    if "十" not in cleaned:
        value = 0
        for char in cleaned:
            digit = _CN_DIGITS.get(char)
            if digit is None:
                return None
            value = value * 10 + digit
        return float(value)
    head, _, tail = cleaned.partition("十")
    if head and head not in _CN_DIGITS or tail and tail not in _CN_DIGITS:
        return None
    return float((_CN_DIGITS[head] if head else 1) * 10 + (_CN_DIGITS[tail] if tail else 0))


def _parse_number(token: str) -> float | None:
    cleaned = token.strip()
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return _cn_to_number(cleaned)


def _apply_reuse(text: str, roi: dict[str, Any], default_factor: float) -> tuple[float, str | None]:
    value = float(roi.get("reuse_factor", default_factor))
    match = _REUSE_PCT_RE.search(text)
    if not match:
        return value, None
    parsed = _parse_number(match.group(1))
    if parsed is None:
        return value, None
    if match.group(2) or parsed > 1.0:
        parsed /= 100.0
    return parsed, f"reuse_factor={round(parsed, 4)}"


def _apply_discount(
    draft: dict[str, Any], text: str, original: float, sum_hours: Callable[..., float]
) -> tuple[float, str | None]:
    match = _DISCOUNT_RE.search(text)
    if not match:
        return original, None
    discount = _parse_number(match.group(1))
    if discount is None:
        return original, None
    scale = discount / 10.0 if discount > 1.0 else discount
    estimate = draft.get("estimate")
    if isinstance(estimate, dict) and estimate:
        draft["estimate"] = {
            key: round(float(value) * scale, 2)
            if isinstance(value, (int, float)) and not isinstance(value, bool)
            else value
            for key, value in estimate.items()
        }
        original = sum_hours(draft["estimate"])
    else:
        original = round(original * scale, 2)
    return original, f"hours_scale={round(scale, 3)}"


def _apply_hours(text: str, original: float) -> tuple[float, str | None]:
    match = _HOURS_SET_RE.search(text)
    if not match:
        return original, None
    hours = _parse_number(match.group(1))
    return (hours, f"original_hours={hours}") if hours is not None else (original, None)


def _apply_name(draft: dict[str, Any], text: str) -> str | None:
    match = _RENAME_RE.search(text)
    if not match:
        return None
    name = match.group(1).strip()
    if not name:
        return None
    draft["name"] = name
    return f"name={name}"


def _apply_remove(draft: dict[str, Any], text: str) -> str | None:
    match = _REMOVE_NTH_RE.search(text)
    if not match:
        return None
    ordinal = _parse_number(match.group(1))
    index = int(ordinal) - 1 if ordinal is not None else -1
    key = next(
        (
            name
            for name in ("items", "acceptance")
            if isinstance(draft.get(name), list) and draft[name]
        ),
        None,
    )
    if key is None or not 0 <= index < len(draft[key]):
        return None
    updated = list(draft[key])
    updated.pop(index)
    draft[key] = updated
    return f"removed_{key}[{index + 1}]"


def normalize_atom_acceptance(raw: Any) -> list[dict[str, Any]]:
    """把候审草案里的字符串或字典验收条目规范化为 AtomCreate 接受的字典列表。"""
    if not isinstance(raw, list):
        return []
    result: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, dict) and any(str(v).strip() for v in item.values() if v is not None):
            result.append(dict(item))
        elif isinstance(item, str) and item.strip():
            text = item.strip()
            result.append(
                {
                    "scenario": text[:40],
                    "given": "",
                    "when": "",
                    "then": text,
                    "category": "main",
                }
            )
    return result


def build_promoted_atom_create(
    candidate: Any,
    *,
    code: str,
    name: str,
    module_path: str,
    domain: str | None,
    statement: str | None,
    estimate: dict | None,
    acceptance: list | None,
) -> dict[str, Any]:
    """组装入库标准功能的参数字典，自动吸收草案验收标准与终端角色。"""
    draft_acc = candidate.draft.get("acceptance") if isinstance(candidate.draft, dict) else []
    raw_acc = acceptance if acceptance is not None else draft_acc
    return {
        "code": code,
        "name": name,
        "module_path": module_path,
        "domain": domain,
        "statement": statement or candidate.statement or candidate.raw_text,
        "scope": {
            "terminals": list(candidate.terminals or []),
            "roles": list(candidate.roles or []),
        },
        "estimate": estimate or {},
        "acceptance": normalize_atom_acceptance(raw_acc),
    }
