"""方案闭环审核的确定性预检：不调用模型，先抓机械硬伤。

产出结构与闭环审核 `issues` 完全一致，供服务层直接并入最终结论。
所有文案都用商务大白话，不暴露 layer/frontend/字段名等研发术语。
"""

from __future__ import annotations

import re
from typing import Any

from app.services.closure_review_linter_answers import (
    acceptance_answers,
    dependency_answers,
    open_question_answers,
    page_answers,
    role_answers,
    terminal_answers,
)

MAX_TITLE = 300
MAX_EVIDENCE = 2000
MAX_SUGGESTION = 2000
MAX_LISTED_NAMES = 5

_FRONTEND_LAYERS = frozenset({"frontend", "both"})
_READONLY_HINTS = ("查询", "查看", "浏览", "检索", "统计", "报表", "看板")
_CONFIG_HINTS = ("配置", "设置", "字典", "参数")
# 只列真正的写操作动词；“退款/下单”等名词性业务词不算，避免误伤“维护退款原因字典配置”。
_CHANGE_HINTS = (
    "提交",
    "审批",
    "审核",
    "新建",
    "新增",
    "修改",
    "编辑",
    "删除",
    "作废",
    "撤回",
    "导入",
    "启用",
    "停用",
)


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _issue(
    title: str,
    dimension: str,
    requirement_ids: list[str],
    evidence: str,
    suggestion: str,
    suggested_answers: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "title": title[:MAX_TITLE],
        "dimension": dimension,
        "severity": "clarify",
        "requirement_ids": requirement_ids,
        "evidence": evidence[:MAX_EVIDENCE],
        "suggestion": suggestion[:MAX_SUGGESTION],
        "suggested_answers": list(suggested_answers or []),
    }


def _term_list(raw: Any) -> list[str]:
    values = raw if isinstance(raw, list) else []
    return [value.strip() for value in values if isinstance(value, str) and value.strip()]


def _has_business_terms(row: dict[str, Any], singular: str, plural: str) -> bool:
    return bool(_text(row.get(singular))) or bool(_term_list(row.get(plural)))


def _requirement_ids(rows: list[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    for row in rows:
        requirement_id = _text(row.get("id"))
        if requirement_id and requirement_id not in ids:
            ids.append(requirement_id)
    return ids


def _names(rows: list[dict[str, Any]]) -> str:
    labels = [_text(row.get("name")) or _text(row.get("code")) or "未命名需求" for row in rows]
    shown = "、".join(f"“{label}”" for label in labels[:MAX_LISTED_NAMES])
    if len(labels) > MAX_LISTED_NAMES:
        shown += f" 等 {len(labels)} 条需求"
    return shown


def _requirement_rows(scope: dict[str, Any]) -> list[dict[str, Any]]:
    raw = scope.get("requirements")
    return [row for row in raw if isinstance(row, dict)] if isinstance(raw, list) else []


def _open_question_issues(scope: dict[str, Any]) -> list[dict[str, Any]]:
    raw = scope.get("confirmation_questions")
    questions = [
        question
        for question in (raw if isinstance(raw, list) else [])
        if isinstance(question, dict)
        and question.get("required")
        and question.get("status") == "open"
        and _text(question.get("question"))
    ]
    if not questions:
        return []
    shown = "；".join(f"“{_text(item.get('question'))}”" for item in questions[:MAX_LISTED_NAMES])
    if len(questions) > MAX_LISTED_NAMES:
        shown += f" 等 {len(questions)} 个问题"
    return [
        _issue(
            "必答问题尚未确认",
            "前置数据与规则",
            [],
            f"以下必答问题仍没有答复：{shown}。",
            "请先由业务方逐条答复这些问题，再重新发起闭环审核。",
            open_question_answers(),
        )
    ]


def _missing_terminal_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in rows if not _has_business_terms(row, "terminal", "terminals")]


def _missing_role_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in rows if not _has_business_terms(row, "role", "roles")]


def _missing_page_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        row
        for row in rows
        if _text(row.get("layer")).lower() in _FRONTEND_LAYERS and not _text(row.get("page_name"))
    ]


def _normalize_term(value: str) -> str:
    return re.sub(r"\s+", "", value).casefold()


def _dependency_names(row: dict[str, Any]) -> list[str]:
    raw = row.get("backend_dependencies")
    if not isinstance(raw, list):
        return []
    names: list[str] = []
    for item in raw:
        if isinstance(item, str) and item.strip():
            names.append(item.strip())
        elif isinstance(item, dict):
            label = _text(item.get("name")) or _text(item.get("title"))
            if label:
                names.append(label)
    return names


def _feature_terms(scope_rows: list[dict[str, Any]]) -> set[str]:
    terms: set[str] = set()
    for row in scope_rows:
        for key in ("name", "code"):
            text = _text(row.get(key))
            if text:
                terms.add(_normalize_term(text))
        atom = row.get("atom")
        if isinstance(atom, dict):
            for key in ("name", "code"):
                text = _text(atom.get(key))
                if text:
                    terms.add(_normalize_term(text))
    return terms


def _dependency_matches(dependency: str, feature_terms: set[str]) -> bool:
    """规范化后等值匹配；对不上宁可报 clarify 让业务确认，也不做子串放行。"""
    target = _normalize_term(dependency)
    return not target or target in feature_terms


def _dangling_dependencies(
    rows: list[dict[str, Any]], feature_terms: set[str]
) -> list[tuple[dict[str, Any], list[str]]]:
    result: list[tuple[dict[str, Any], list[str]]] = []
    for row in rows:
        dangling = [
            name for name in _dependency_names(row) if not _dependency_matches(name, feature_terms)
        ]
        if dangling:
            result.append((row, dangling))
    return result


def _needs_acceptance(row: dict[str, Any]) -> bool:
    """只读查询与简单配置不强行要求验收标准；判断只看现有业务字段。"""
    text = " ".join(
        filter(
            None,
            (
                _text(row.get("name")),
                _text(row.get("description")),
                _text(row.get("statement")),
                _text(row.get("module")),
            ),
        )
    )
    if not text:
        return False
    # 变更类关键词优先：含写操作的需求一律要求验收，即使名字里带「配置/参数」。
    if any(hint in text for hint in _CHANGE_HINTS):
        return True
    if any(hint in text for hint in _CONFIG_HINTS):
        return False
    # shortcut: 纯关键词判断只读功能，业务用词变化后需升级为结构化标记
    return not any(hint in text for hint in _READONLY_HINTS)


def _acceptance_values(row: dict[str, Any]) -> list[Any]:
    """只把非空字符串与有键值的对象当作有效验收条目；[{}]、[""]、[None] 不算。"""
    raw = row.get("acceptance")
    if not isinstance(raw, list):
        return []
    return [
        item
        for item in raw
        if (isinstance(item, str) and item.strip())
        or (
            isinstance(item, dict)
            and any(value.strip() for value in item.values() if isinstance(value, str))
        )
    ]


def _missing_acceptance_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in rows if not _acceptance_values(row) and _needs_acceptance(row)]


def _aggregate(
    rows: list[dict[str, Any]],
    title: str,
    dimension: str,
    evidence: str,
    suggestion: str,
    suggested_answers: list[str] | None = None,
) -> list[dict[str, Any]]:
    if not rows:
        return []
    return [
        _issue(
            title,
            dimension,
            _requirement_ids(rows),
            evidence.format(names=_names(rows)),
            suggestion,
            suggested_answers,
        )
    ]


def lint_scope(scope: dict[str, Any]) -> list[dict[str, Any]]:
    """对一份服务端快照做纯确定性检查，返回闭环审核同构的问题列表。"""
    if not isinstance(scope, dict):
        return []
    rows = _requirement_rows(scope)
    feature_terms = _feature_terms(rows)
    issues = _open_question_issues(scope)
    issues.extend(
        _aggregate(
            _missing_terminal_rows(rows),
            "未说明适用于哪些业务端",
            "发起与角色",
            "{names} 没有说明在哪个业务端使用（管理后台、移动端或大屏）。",
            "请逐条补充该功能应在哪个业务端使用。",
            terminal_answers(scope),
        )
    )
    issues.extend(
        _aggregate(
            _missing_role_rows(rows),
            "未说明主要业务角色",
            "发起与角色",
            "{names} 没有说明由哪类业务角色使用或操作。",
            "请逐条补充主要使用角色，例如客服、财务、门店店长。",
            role_answers(),
        )
    )
    issues.extend(
        _aggregate(
            _missing_page_rows(rows),
            "未说明所属页面",
            "正常处理与交接",
            "{names} 涉及界面操作，但没有说明属于哪个页面。",
            "请补充这些功能所在的页面名称，方便后续核对页面内流程是否完整。",
            page_answers(),
        )
    )
    dangling = _dangling_dependencies(rows, feature_terms)
    if dangling:
        shown = "；".join(
            f"{_names([row])} 依赖“{'、'.join(names[:MAX_LISTED_NAMES])}”"
            for row, names in dangling[:MAX_LISTED_NAMES]
        )
        if len(dangling) > MAX_LISTED_NAMES:
            shown += f" 等 {len(dangling)} 条需求"
        issues.append(
            _issue(
                "依赖的功能不在当前方案中",
                "前置数据与规则",
                _requirement_ids([row for row, _names_ in dangling]),
                f"{shown}，但当前方案清单中没有找到这些功能。",
                "请确认这些依赖是否需要一并纳入本项目，或把依赖名称改成方案中已有的功能。",
                dependency_answers(),
            )
        )
    issues.extend(
        _aggregate(
            _missing_acceptance_rows(rows),
            "缺少可验收的完成标准",
            "结束与验收",
            "{names} 没有说明怎样算完成、怎样验收。",
            "请为这些功能补充可观察的验收场景，说明什么结果算通过。",
            acceptance_answers(scope),
        )
    )
    return issues


__all__ = ["lint_scope"]
