"""Naming and validation rules for family aggregation."""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from app.extract.canonical_lexicon import ACTIONS, action_of
from app.extract.family_patterns import (
    _ACTION_GROUP,
    _BAD_STATEMENT,
    _CATEGORY_DOMAIN,
    _CATEGORY_RULES,
    _DIMENSION_CONTEXT,
    _GENERIC_MODULE,
    _OBJECT_STOP,
    _ROLE_WORDS,
    _VARIANT_PATTERNS,
)


def _category(module: str, statement: str = "") -> str:
    parts = [part.strip() for part in str(module or "").split("/") if part.strip()]
    parts = [part for part in parts if part not in _GENERIC_MODULE]
    module_text = " ".join(parts)
    for label, pattern in _CATEGORY_RULES:
        if pattern.search(module_text):
            return label
    for label, pattern in _CATEGORY_RULES:
        if pattern.search(statement):
            return label
    return "未分类"


def _object_head(statement: str) -> str:
    text = statement
    text = re.sub(r"^(?:用户|管理员|员工|商家|企业|系统|平台)(?:可|在)?", "", text)
    for _label, pattern in ACTIONS:
        text = pattern.sub("", text)
    text = _ROLE_WORDS.sub("", text)
    text = _OBJECT_STOP.sub("", text)
    text = re.sub(r"[，,。；;：:、/｜|（）()\[\]【】\s]", "", text)
    return text[:6] or "泛需求"


def _family_key(row: dict[str, str]) -> tuple[str, str, str]:
    action = _ACTION_GROUP.get(action_of(row["原子陈述"]) or "管理", "管理")
    category = _category(row["模块路径"], row["原子陈述"])
    domain = _CATEGORY_DOMAIN.get(category, row["业务域"])
    if category in {"通用", "未分类"}:
        category = f"未分类/{_object_head(row['原子陈述'])}"
    return domain, category, action


def _variant_values(rows: list[dict[str, str]], category: str, action: str) -> dict[str, list[str]]:
    values: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        if row.get("终端") and row["终端"] != "通用":
            values["终端"].add(row["终端"])
        if row.get("角色"):
            values["角色"].add(row["角色"])
        text = " ".join(
            [
                row.get("原子陈述", ""),
                row.get("模块路径", ""),
                row.get("变体值", ""),
            ]
        )
        for dimension, patterns in _VARIANT_PATTERNS.items():
            allowed = _DIMENSION_CONTEXT.get(dimension, set())
            if allowed and category not in allowed and action not in allowed:
                continue
            for label, pattern in patterns:
                if pattern.search(text):
                    values[dimension].add(label)
    return {dimension: sorted(items) for dimension, items in values.items() if len(items) >= 1}


def _clean_module(rows: list[dict[str, str]], category: str) -> str:
    counts = Counter()
    for row in rows:
        module = " / ".join(
            part.strip()
            for part in str(row.get("模块路径", "")).split("/")
            if part.strip() and part.strip() not in _GENERIC_MODULE
        )
        if module:
            counts[module[:80]] += 1
    if counts:
        return counts.most_common(1)[0][0]
    return category


def _representative(rows: list[dict[str, str]], curated_ids: set[str]) -> dict[str, str]:
    curated = [
        row
        for row in rows
        if row.get("规范ID") in curated_ids
        and float(row.get("质量分") or 0) >= 0.7
        and 6 <= len(row.get("原子陈述", "")) <= 60
    ]
    pool = curated or rows

    def score(row: dict[str, str]) -> tuple[float, int, int]:
        try:
            quality = float(row.get("质量分") or 0)
        except ValueError:
            quality = 0.0
        try:
            evidence = int(row.get("证据数") or 0)
        except ValueError:
            evidence = 0
        statement = row.get("原子陈述", "")
        length_bonus = 1 if 6 <= len(statement) <= 60 else 0
        return quality, evidence, length_bonus

    return max(pool, key=score)


def _compose_statement(role: str, terminal: str, action: str, category: str) -> str:
    if category.startswith("未分类/"):
        behavior = f"{action}{category.split('/', 1)[1]}"
    elif action == "查看" and category == "登录":
        behavior = "查看登录记录"
    elif action == "查看" and category == "数据":
        behavior = "查看数据统计"
    elif action == "查看" and category == "商家":
        behavior = "查看商家信息"
    elif action == "查看" and category in {"教育", "医疗", "人力"}:
        behavior = f"查看{category}信息"
    elif category and category != action:
        behavior = f"{action}{category}"
    else:
        behavior = category or action
    if terminal and terminal != "通用":
        return f"{role}在{terminal}{behavior}"
    return f"{role}可{behavior}"


def _variant_statement(
    role: str,
    terminal: str,
    action: str,
    category: str,
    variants: dict[str, list[str]],
) -> str:
    place = f"在{terminal}" if terminal and terminal != "通用" else ""
    rules = [
        (category == "登录" and action in {"登录", "注册"}, "登录方式", 8, "登录", "通过"),
        (action == "提现", "提现方式", 6, "提现", "通过"),
        (action in {"支付", "下单", "购买"} or category == "支付", "支付方式", 8, "支付", "通过"),
        (
            category in {"订单", "履约", "交易"} and action in {"查看", "管理", "查询"},
            "订单状态",
            8,
            "订单",
            "查看",
        ),
        (
            category in {"履约", "订单"} and action in {"选择", "配送", "发货"},
            "配送方式",
            6,
            "方式",
            "选择",
        ),
        (category == "内容", "内容类型", 6, "内容", "查看"),
        (category == "预约", "预约方式", 6, "预约", "通过"),
        (category == "登录" and action in {"认证", "注册"}, "认证方式", 6, "认证", "通过"),
    ]
    for matched, dimension, limit, noun, verb in rules:
        values = variants.get(dimension, [])
        if matched and len(values) >= 3:
            if noun == "订单":
                return f"{role}{place}查看订单，状态包括{'、'.join(values[:limit])}"
            return f"{role}{place}{verb}{'、'.join(values[:limit])}{noun}"
    if category == "会员" and action in {"查看", "管理", "查询"}:
        return f"{role}{place}{'查看会员权益' if action == '查看' else f'{action}会员权益'}"
    if category == "数据" and len(variants.get("统计周期", [])) >= 3:
        values = "、".join(variants["统计周期"][:6])
        return f"{role}{place}按{values}{'统计' if action == '统计' else '查看数据'}"
    return _compose_statement(role, terminal, action, category)


def _statement_clean(statement: str) -> bool:
    if not 6 <= len(statement) <= 60:
        return False
    if _BAD_STATEMENT.search(statement):
        return False
    actions = {label for label, pattern in ACTIONS if pattern.search(statement)}
    if len(actions) >= 2:
        return False
    return bool(
        re.match(
            r"^(?:用户|管理员|员工|商家|企业|系统|平台|医生|教师|教练|房主|"
            r"学员|学生|经销商|销售员|业务员|采购方)",
            statement,
        )
    )


def _clean_list(values: list[str], limit: int = 3) -> str:
    result: list[str] = []
    for value in values:
        value = str(value or "").strip()
        if not value or value in result:
            continue
        if value == "前置条件满足后执行":
            continue
        result.append(value)
        if len(result) >= limit:
            break
    return "；".join(result)
