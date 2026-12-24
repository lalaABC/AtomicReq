"""Assemble one family row and its variant record from grouped atoms."""

from __future__ import annotations

import hashlib
import json
from collections import Counter

from app.extract.canonical_infer import _acceptance, _estimate
from app.extract.classify_display import DISPLAY_DOMAIN as _DISPLAY_DOMAIN
from app.extract.family_rules import (
    _clean_list,
    _clean_module,
    _representative,
    _statement_clean,
    _variant_statement,
    _variant_values,
)


def _append_family(domain, category, action, rows, curated_ids, family_rows, variant_records):
    display_category = category.split("/", 1)[0] if category.startswith("未分类/") else category
    rep = _representative(rows, curated_ids)
    variants = _variant_values(rows, display_category, action)
    role = Counter(row.get("角色", "") for row in rows if row.get("角色")).most_common(1)
    terminal = Counter(
        row.get("终端", "") for row in rows if row.get("终端") and row.get("终端") != "通用"
    ).most_common(1)
    role_value = (role[0][0] if role else "") or rep.get("角色") or "用户"
    terminal_value = (terminal[0][0] if terminal else "") or rep.get("终端") or "通用"
    statement = rep.get("原子陈述", "")
    semantic_variants = sum(
        len(items) for dimension, items in variants.items() if dimension not in {"终端", "角色"}
    )
    if len(rows) >= 6 or semantic_variants >= 3 or not _statement_clean(statement):
        statement = _variant_statement(role_value, terminal_value, action, category, variants)
    module = _clean_module(rows, display_category)
    conditions = _clean_list([row.get("条件", "") for row in rows])
    rules = _clean_list([row.get("固有规则", "") for row in rows])
    exclusions = _clean_list([row.get("排除项", "") for row in rows])
    if not rules:
        rules = "前置条件满足后执行"
    domain_en = rep.get("规范键", "").split("|")[0] or "other"
    estimate = _estimate(domain_en, action, statement)
    acceptance = _acceptance(action, statement)
    quality, evidence_total, sources = _family_stats(rows)
    is_curated = any(row.get("规范ID") in curated_ids for row in rows)
    base_reasons = _family_reasons(domain, rows, is_curated, quality, module, display_category)
    statement_ok = _statement_clean(statement)
    reasons = list(base_reasons)
    if not statement_ok:
        reasons.append("statement_unclean")
    if base_reasons:
        status = "needs_review"
    elif statement_ok:
        status = "curated_seed" if is_curated else "gold"
    else:
        status = "ready_for_review"

    family_id = "fam_" + hashlib.sha1(f"{domain}|{category}|{action}".encode()).hexdigest()[:12]
    if category.startswith("未分类/"):
        family_name = f"{action}{category.split('/', 1)[1]}"
    else:
        family_name = f"{action}{category}" if category and category != action else category
    family_row = {
        "族ID": family_id,
        "族名称": family_name,
        "业务域": _DISPLAY_DOMAIN.get(domain, domain),
        "分类": display_category,
        "动作": action,
        "代表陈述": statement,
        "模块路径": module,
        "角色": role_value,
        "终端": terminal_value,
        "变体维度": json.dumps(variants, ensure_ascii=False),
        "变体数": sum(len(items) for items in variants.values()),
        "成员数": len(rows),
        "来源文件数": len(sources),
        "证据总数": evidence_total,
        "质量分": quality,
        "常见条件": conditions,
        "常见规则": rules,
        "常见排除": exclusions,
        "验收准则": json.dumps(acceptance, ensure_ascii=False),
        "五维工时": json.dumps(estimate, ensure_ascii=False),
        "复核状态": status,
        "复核原因": "、".join(reasons),
        "族键": f"{domain}|{category}|{action}",
    }
    family_rows.append(family_row)
    variant_records.append(
        {
            **family_row,
            "变体明细": variants,
            "代表原子": rep.get("规范ID", ""),
            "成员样本": [
                {
                    "id": row.get("规范ID", ""),
                    "statement": row.get("原子陈述", ""),
                    "role": row.get("角色", ""),
                    "terminal": row.get("终端", ""),
                    "module": row.get("模块路径", ""),
                    "quality": row.get("质量分", ""),
                    "evidence": row.get("证据数", ""),
                }
                for row in sorted(
                    rows,
                    key=lambda row: (
                        -float(row.get("质量分") or 0),
                        -int(row.get("证据数") or 0),
                    ),
                )[:20]
            ],
        }
    )
    return family_id


def _family_stats(rows):
    qualities = []
    evidence = 0
    sources = set()
    for row in rows:
        try:
            qualities.append(float(row.get("质量分") or 0))
        except ValueError:
            pass
        try:
            evidence += int(row.get("证据数") or 0)
        except ValueError:
            pass
        if row.get("代表来源"):
            sources.add(row["代表来源"])
    return round(sum(qualities) / len(qualities), 3) if qualities else 0.0, evidence, sources


def _family_reasons(domain, rows, curated, quality, module, category):
    reasons = []
    if domain == "其他":
        reasons.append("domain_other")
    if len(rows) == 1 and not curated:
        reasons.append("singleton")
    if not curated and quality < 0.62:
        reasons.append("low_quality")
    if module in {"未分类", "功能文档", "√", "其他"}:
        reasons.append("module_unclean")
    if category == "未分类":
        reasons.append("unclassified")
    return reasons
