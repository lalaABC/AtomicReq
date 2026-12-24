from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from difflib import SequenceMatcher
from typing import Any

DOMAIN_ABBR = {
    "账号与权限": "IAM",
    "客户与增长": "CRM",
    "商品与交易": "TRD",
    "支付与结算": "PAY",
    "履约与售后": "FUL",
    "内容与运营": "CNT",
    "数据与智能": "DAT",
    "系统与集成": "INT",
    "组织与人力": "HR",
    "行业专属": "IND",
}


def _norm(text: str) -> str:
    text = re.sub(r"\s+", "", str(text or ""))
    text = re.sub(r"[，,。；;：:、/｜|（）()\[\]【】\"“”'‘’]", "", text)
    return text


def _json(value: str, default: Any) -> Any:
    try:
        return json.loads(value) if value else default
    except json.JSONDecodeError:
        return default


def _split(value: str) -> list[str]:
    return [
        part.strip()
        for part in re.split(r"[；;]", value or "")
        if part.strip() and part.strip() != "前置条件满足后执行"
    ]


def _atom_name(statement: str, role: str, terminal: str, fallback: str) -> str:
    text = statement
    if role:
        text = re.sub(rf"^{re.escape(role)}(?:可)?", "", text)
    if terminal and terminal != "通用":
        text = re.sub(rf"^在{re.escape(terminal)}", "", text)
    text = text.strip("，,。；;：: ")
    return text[:40] or fallback


def _complexity(estimate: dict[str, Any]) -> str:
    total = sum(float(value or 0) for value in estimate.values())
    if total <= 16:
        return "simple"
    if total <= 40:
        return "medium"
    return "complex"


def _match(name: str, statement: str, existing: list[dict[str, str]]) -> tuple[str, float]:
    name_norm = _norm(name)
    statement_norm = _norm(statement)
    best_code = ""
    best_score = 0.0
    for atom in existing:
        if atom["name_norm"] == name_norm:
            score = 1.0
        else:
            score = SequenceMatcher(None, statement_norm, atom["statement_norm"]).ratio()
        if score > best_score:
            best_score = score
            best_code = atom["code"]
    return best_code, round(best_score, 3)


def _family_and_atom_codes(
    row: dict[str, str],
    family_codes: dict[tuple[str, str], str],
    family_index: Counter[str],
    atom_index: Counter[str],
    used_codes: set[str],
) -> tuple[str, str]:
    domain = row.get("v2业务域", "")
    capability = row.get("v2能力域", "")
    abbr = DOMAIN_ABBR.get(domain, "GEN")
    family_key = (domain, capability)
    if family_key not in family_codes:
        family_index[abbr] += 1
        family_codes[family_key] = f"FAM-V2-{abbr}-{family_index[abbr]:03d}"
    atom_index[abbr] += 1
    atom_code = f"REQ-V2-{abbr}-{atom_index[abbr]:04d}"
    while atom_code in used_codes:
        atom_index[abbr] += 1
        atom_code = f"REQ-V2-{abbr}-{atom_index[abbr]:04d}"
    used_codes.add(atom_code)
    return family_codes[family_key], atom_code


def _build_content(
    row: dict[str, str],
    full: dict[str, str],
    conditions: list[str],
    variant_dimensions: Any,
) -> dict[str, Any]:
    domain = row.get("v2业务域", "")
    industry = row.get("v2行业", "通用")
    return {
        "v2": {
            "domain": domain,
            "capability": row.get("v2能力域", ""),
            "subcapability": row.get("v2能力子域", ""),
            "industry": industry,
            "industry_tags": row.get("v2行业标签", industry),
            "requirement_type": row.get("v2需求类型", "功能"),
            "basis": row.get("v2分类依据", ""),
            "confidence": row.get("v2置信度", ""),
        },
        "v1": {
            "domain": row.get("v1业务域", ""),
            "category": row.get("v1分类", ""),
            "action": row.get("v1动作", ""),
        },
        "role": row.get("角色", ""),
        "terminal": row.get("终端", ""),
        "conditions": conditions,
        "variant_dimensions": variant_dimensions,
        "evidence": {
            "members": int(full.get("成员数") or 0),
            "sources": int(full.get("来源文件数") or 0),
            "source_file": full.get("代表来源", ""),
            "quality": float(full.get("质量分") or 0),
        },
    }


def _build_atom(
    row: dict[str, str],
    full: dict[str, str],
    *,
    atom_code: str,
    name: str,
    statement: str,
    family_code: str,
    estimate: Any,
    acceptance: Any,
    variant_dimensions: Any,
    match_code: str,
    match_score: float,
) -> dict[str, Any]:
    domain = row.get("v2业务域", "")
    capability = row.get("v2能力域", "")
    subcapability = row.get("v2能力子域", "")
    industry = row.get("v2行业", "通用")
    status = "基石" if row.get("分类状态") == "基石" else "通用"
    action = "link" if match_score >= 0.9 else "merge_review" if match_score >= 0.8 else "create"
    return {
        "建议动作": action,
        "优先级": "P0" if status == "基石" else "P1",
        "原子编码": atom_code,
        "原子名称": name,
        "原子陈述": statement,
        "业务域": domain,
        "能力域": capability,
        "能力子域": subcapability,
        "行业": industry,
        "需求类型": row.get("v2需求类型", ""),
        "模块路径": f"{domain}/{capability}/{subcapability}",
        "角色": row.get("角色", ""),
        "终端": row.get("终端", ""),
        "复用范围": "generic" if industry == "通用" else "industry",
        "变体维度": json.dumps(variant_dimensions, ensure_ascii=False),
        "五维工时": json.dumps(estimate, ensure_ascii=False),
        "验收条数": len(acceptance),
        "质量分": full.get("质量分", ""),
        "证据数": full.get("证据数", ""),
        "现有匹配原子": match_code,
        "匹配分数": match_score,
        "族编码": family_code,
        "族名称": capability,
        "来源": full.get("代表来源", ""),
        "复核状态": status,
    }


def _build_version(
    row: dict[str, str],
    *,
    atom_code: str,
    statement: str,
    content: dict[str, Any],
    content_hash: str,
    family_code: str,
    rules: list[str],
    exclusions: list[str],
    estimate: Any,
    acceptance: Any,
) -> dict[str, Any]:
    industry = row.get("v2行业", "通用")
    return {
        "atom_code": atom_code,
        "semver": "0.1.0",
        "status": "draft",
        "statement": statement,
        "scope": {
            "roles": [row.get("角色", "")],
            "terminals": [row.get("终端", "")],
            "industry": industry,
            "requirement_type": row.get("v2需求类型", ""),
        },
        "content": content,
        "rules": rules,
        "exclusions": exclusions,
        "estimate": estimate,
        "acceptance": acceptance,
        "content_hash": content_hash,
        "family_code": family_code,
    }


def _build_variants(atom_code: str, variant_dimensions: dict[str, Any]) -> list[dict[str, Any]]:
    variants = []
    for dimension, values in variant_dimensions.items():
        if dimension in {"终端", "角色"} or not values:
            continue
        variants.append(
            {
                "atom_code": atom_code,
                "key": dimension,
                "name": dimension,
                "type": "multi_select",
                "required": False,
                "default_value": values[0],
                "options": values,
                "rules": {},
                "estimate_delta": {},
                "acceptance_delta": [],
            }
        )
    return variants


def build_rows(
    clean: list[dict[str, str]],
    family_rows: dict[str, dict[str, str]],
    existing: list[dict[str, str]],
) -> dict[str, Any]:
    family_codes: dict[tuple[str, str], str] = {}
    family_index: Counter[str] = Counter()
    atom_index: Counter[str] = Counter()
    atoms: list[dict[str, Any]] = []
    versions: list[dict[str, Any]] = []
    variants: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    invalid: list[dict[str, str]] = []
    used_codes: set[str] = set()
    ordered = sorted(
        clean,
        key=lambda row: (
            row.get("v2业务域", ""),
            row.get("v2能力域", ""),
            row.get("v2能力子域", ""),
            row.get("族名称", ""),
            row.get("族ID", ""),
        ),
    )
    for row in ordered:
        family_id = row.get("族ID", "")
        full = family_rows.get(family_id)
        if full is None:
            invalid.append({"族ID": family_id, "reason": "missing_family_source"})
            continue
        family_code, atom_code = _family_and_atom_codes(
            row, family_codes, family_index, atom_index, used_codes
        )
        statement = row.get("代表陈述", "")
        name = _atom_name(
            statement,
            row.get("角色", ""),
            row.get("终端", ""),
            row.get("族名称") or row.get("v2能力子域") or atom_code,
        )
        estimate = _json(full.get("五维工时", ""), {})
        acceptance = _json(full.get("验收准则", ""), [])
        variant_dimensions = _json(full.get("变体维度", ""), {})
        rules = _split(full.get("固有规则", ""))
        exclusions = _split(full.get("排除项", ""))
        conditions = _split(full.get("条件", ""))
        match_code, match_score = _match(name, statement, existing)
        atom = _build_atom(
            row,
            full,
            atom_code=atom_code,
            name=name,
            statement=statement,
            family_code=family_code,
            estimate=estimate,
            acceptance=acceptance,
            variant_dimensions=variant_dimensions,
            match_code=match_code,
            match_score=match_score,
        )
        atoms.append(atom)
        if atom["建议动作"] != "create":
            conflicts.append(
                {
                    "atom_code": atom_code,
                    "name": name,
                    "statement": statement,
                    "existing_code": match_code,
                    "score": match_score,
                    "suggested_action": atom["建议动作"],
                }
            )
        if not all(
            [
                name,
                statement,
                row.get("v2业务域", ""),
                row.get("v2能力域", ""),
                row.get("v2能力子域", ""),
                atom["模块路径"],
                row.get("角色"),
                row.get("终端"),
                estimate,
                acceptance,
            ]
        ):
            invalid.append({"族ID": family_id, "reason": "missing_required_field"})
        content = _build_content(row, full, conditions, variant_dimensions)
        content_hash = hashlib.sha256(
            json.dumps(content, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        versions.append(
            _build_version(
                row,
                atom_code=atom_code,
                statement=statement,
                content=content,
                content_hash=content_hash,
                family_code=family_code,
                rules=rules,
                exclusions=exclusions,
                estimate=estimate,
                acceptance=acceptance,
            )
        )
        variants.extend(_build_variants(atom_code, variant_dimensions))
    return {
        "family_codes": family_codes,
        "atoms": atoms,
        "versions": versions,
        "variants": variants,
        "conflicts": conflicts,
        "invalid": invalid,
    }
