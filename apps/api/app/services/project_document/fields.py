"""Reusable business-field extraction for project scope documents.

This module knows how to turn project requirement JSON into business-readable
facts: scope text, roles / endpoints, confirmations, exclusions, structured
Given/When/Then acceptance and resource-completeness gaps.  It contains no
rendering and no database access.
"""

from __future__ import annotations

import re
from typing import Any

from app.services.customer_scope import _confirmed
from app.services.project_document.constants import (
    _BRIEF_LIMIT,
    _SPACE_RE,
    _TEXT_KEYS,
    ACCEPTANCE_CATEGORY_LABELS,
    TERM_SPLIT_RE,
    ExportAudience,
)


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    return ""


def _int_value(value: Any) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _unique(values: Any) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values if isinstance(values, (list, tuple, set)) else [values]:
        text = _text(value)
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def _collect_texts(value: Any, keys: tuple[str, ...] = _TEXT_KEYS) -> list[str]:
    result: list[str] = []
    if isinstance(value, str):
        result.append(value.strip())
    elif isinstance(value, (int, float)):
        result.append(str(value))
    elif isinstance(value, dict):
        for key in keys:
            if key in value:
                result.extend(_collect_texts(value.get(key), keys))
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            result.extend(_collect_texts(item, keys))
    return _unique([item for item in result if item])


def _format_value(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            rendered = _format_value(item)
            if rendered:
                parts.append(f"{key}：{rendered}")
        return "；".join(parts)
    if isinstance(value, (list, tuple, set)):
        parts = [_format_value(item) for item in value]
        return "；".join(part for part in parts if part)
    return ""


def _split_terms(value: Any) -> list[str]:
    if isinstance(value, str):
        # 角色和业务端的括注中也会包含斜杠、顿号，只在括号外分隔。
        parts = []
        start = depth = 0
        for index, char in enumerate(value):
            if char in "（(【[":
                depth += 1
            elif char in "）)】]":
                depth = max(0, depth - 1)
            elif not depth and TERM_SPLIT_RE.fullmatch(char):
                parts.append(value[start:index])
                start = index + 1
        return _unique([*parts, value[start:]])
    if isinstance(value, (list, tuple, set)):
        result: list[str] = []
        for item in value:
            result.extend(_split_terms(item))
        return _unique(result)
    return []


def _module_levels(raw_path: Any) -> tuple[str, str]:
    cleaned = str(raw_path or "").strip()
    if not cleaned:
        return "未分类模块", "默认分组"
    parts = [part.strip() for part in re.split(r"[/›>]", cleaned) if part.strip()]
    if len(parts) >= 2:
        return parts[0], " / ".join(parts[1:])
    if len(parts) == 1:
        return parts[0], "默认分组"
    return "未分类模块", "默认分组"


def _collapse(value: Any) -> str:
    return _SPACE_RE.sub(" ", _text(value)).strip()


def _brief(*candidates: Any, limit: int = _BRIEF_LIMIT) -> str:
    for candidate in candidates:
        text = _collapse(candidate)
        if text:
            return text if len(text) <= limit else f"{text[: limit - 1].rstrip()}…"
    return ""


def _normalize_acceptance(raw: Any) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for entry in raw if isinstance(raw, (list, tuple)) else []:
        if isinstance(entry, str):
            scenario = entry.strip()
            if scenario:
                result.append(
                    {
                        "seq": str(len(result) + 1),
                        "scenario": scenario,
                        "given": "",
                        "when": "",
                        "then": "",
                        "category": "",
                    }
                )
            continue
        if not isinstance(entry, dict):
            continue
        scenario = _text(
            entry.get("scenario")
            or entry.get("title")
            or entry.get("text")
            or entry.get("name")
            or entry.get("场景")
        )
        given = _text(entry.get("given") or entry.get("precondition") or entry.get("前提"))
        when = _text(entry.get("when") or entry.get("action") or entry.get("操作"))
        then = _text(entry.get("then") or entry.get("expected") or entry.get("预期"))
        category = _text(entry.get("category") or entry.get("type"))
        if scenario or given or when or then:
            result.append(
                {
                    "seq": _text(entry.get("seq")) or str(len(result) + 1),
                    "visibility": "customer" if _confirmed(entry) else "internal",
                    "scenario": scenario,
                    "given": given,
                    "when": when,
                    "then": then,
                    "category": category,
                }
            )
    return result


def _acceptance_line(item: dict[str, str], *, audience: ExportAudience) -> str:
    scenario = item["scenario"]
    parts: list[str] = []
    if scenario:
        parts.append(scenario)
    if item["given"]:
        parts.append(f"前提：{item['given']}")
    if item["when"]:
        parts.append(f"操作：{item['when']}")
    if item["then"]:
        parts.append(f"预期：{item['then']}")
    if not parts:
        return ""
    label = ACCEPTANCE_CATEGORY_LABELS.get(item["category"].lower(), "")
    if audience == "internal" and label:
        return f"{label}：" + "；".join(parts)
    return "场景：" + "；".join(parts)


def _confirmation_rules(project_rules: Any) -> dict[str, list[str]]:
    fields: list[str] = []
    permissions: list[str] = []
    rules: list[str] = []
    constraints: list[str] = []
    for row in project_rules or []:
        if not isinstance(row, dict):
            continue
        if row.get("kind") != "agent_assembly_confirmation":
            continue
        fields.extend(_collect_texts(row.get("fields")))
        permissions.extend(_collect_texts(row.get("permissions")))
        rules.extend(_collect_texts(row.get("rules")))
        constraints.extend(_collect_texts(row.get("constraints")))
    return {
        "fields": _unique(fields),
        "permissions": _unique(permissions),
        "rules": _unique(rules),
        "constraints": _unique(constraints),
    }


def _pick_content(content: dict[str, Any], aliases: tuple[str, ...]) -> list[str]:
    for key in aliases:
        if key in content:
            value = content[key]
            if isinstance(value, dict):
                rendered = _format_value(value)
                return [rendered] if rendered else []
            return _collect_texts(value)
    return []


def _content_io(version: dict[str, Any]) -> dict[str, list[str]]:
    raw_content = version.get("content")
    content: dict[str, Any] = raw_content if isinstance(raw_content, dict) else {}
    return {
        "scenario": _pick_content(content, ("scenario", "scenarios", "场景")),
        "preconditions": _pick_content(content, ("preconditions", "precondition", "前置条件")),
        "inputs": _pick_content(content, ("inputs", "input", "输入")),
        "outputs": _pick_content(content, ("outputs", "output", "输出")),
    }


def _origin_label(origin: str) -> str:
    if origin == "greenfield":
        return "库外共创"
    if origin == "variant":
        return "功能变体"
    return "标准复用"


def _item_gaps(item: dict[str, Any]) -> list[str]:
    gaps: list[str] = []
    if not item["description"] and not item["statement"]:
        gaps.append("缺少功能说明/能力范围")
    if not item["roles"]:
        gaps.append("未指定业务角色")
    if not item["terminals"]:
        gaps.append("未指定业务端")
    if not item["rules"] and not item["constraints"]:
        gaps.append("业务规则条款未记录" if item["has_rule_refs"] else "未挂载业务规则或业务约束")
    if not item["processes"]:
        gaps.append("未挂载业务流程")
    elif item["has_process_refs"] and not any(
        process["name"] or process["code"] or process["steps"] for process in item["processes"]
    ):
        gaps.append("业务流程名称/节点明细未记录")
    if not item["exclusions"]:
        gaps.append("未记录明确排除/异常边界")
    if not item["acceptance"]:
        gaps.append("未录入结构化验收标准")
    return gaps
