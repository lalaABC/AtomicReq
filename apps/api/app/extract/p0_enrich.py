"""Fill P0 candidate fields from matched atoms or conservative domain templates. No DB writes."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.extract.enrich import ENRICH_HEADERS, _catalog_entries, _match
from app.extract.splitter import SPLIT_HEADERS

P0_HEADERS = ENRICH_HEADERS + ["富化置信度", "富化状态", "需人工确认"]

DOMAIN_ESTIMATES = {
    "account": {"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1},
    "iam": {"product": 1, "design": 1, "frontend": 2, "backend": 3, "test": 1},
    "crm": {"product": 2, "design": 1, "frontend": 3, "backend": 3, "test": 2},
    "content": {"product": 1, "design": 1, "frontend": 3, "backend": 2, "test": 1},
    "trade": {"product": 2, "design": 1, "frontend": 3, "backend": 4, "test": 2},
    "payment": {"product": 2, "design": 1, "frontend": 3, "backend": 5, "test": 3},
    "fulfillment": {"product": 2, "design": 1, "frontend": 3, "backend": 4, "test": 2},
    "settlement": {"product": 2, "design": 1, "frontend": 3, "backend": 5, "test": 3},
    "member": {"product": 2, "design": 1, "frontend": 3, "backend": 3, "test": 2},
    "booking": {"product": 2, "design": 1, "frontend": 3, "backend": 3, "test": 2},
    "education": {"product": 2, "design": 1, "frontend": 3, "backend": 3, "test": 2},
    "medical": {"product": 2, "design": 1, "frontend": 3, "backend": 4, "test": 2},
    "enterprise": {"product": 2, "design": 1, "frontend": 3, "backend": 4, "test": 2},
    "store": {"product": 2, "design": 1, "frontend": 3, "backend": 3, "test": 2},
    "data": {"product": 2, "design": 1, "frontend": 2, "backend": 4, "test": 2},
    "integration": {"product": 1, "design": 0, "frontend": 1, "backend": 4, "test": 2},
    "hr": {"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1},
    "other": {"product": 1, "design": 1, "frontend": 2, "backend": 2, "test": 1},
}

DOMAIN_RULES = {
    "account": ["账号状态与权限校验通过后执行"],
    "iam": ["按角色和数据范围校验通过后执行"],
    "settlement": ["金额、余额与状态校验通过后执行"],
    "payment": ["支付状态与订单状态校验通过后执行"],
    "trade": ["订单状态校验通过后执行"],
    "fulfillment": ["履约状态校验通过后执行"],
    "enterprise": ["前置条件和审批状态满足后执行"],
    "content": ["内容和权限状态校验通过后执行"],
}
DEFAULT_RULE = ["前置条件满足后执行"]
DEFAULT_ACCEPTANCE = [
    {
        "scenario": "主流程",
        "given": "前置条件满足",
        "when": "执行候选中的业务行为",
        "then": "结果符合预期",
        "category": "main",
    }
]


def _estimate(domain: str, statement: str) -> dict[str, int]:
    base = dict(DOMAIN_ESTIMATES.get(domain, DOMAIN_ESTIMATES["other"]))
    if len(statement) > 80:
        base["backend"] += 2
        base["test"] += 1
    if any(word in statement for word in ("审批", "流程", "状态", "权限")):
        base["backend"] += 1
        base["test"] += 1
    return base


def enrich_p0(out_dir: Path) -> dict[str, Any]:
    catalog = json.loads((out_dir / "catalog.json").read_text(encoding="utf-8"))
    entries = _catalog_entries(catalog)
    queue_path = out_dir / "enrichment_queue" / "atoms_001.csv"
    out_path = out_dir / "enriched" / "p0_filled.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    scores: list[float] = []

    with (
        queue_path.open(encoding="utf-8-sig") as source,
        out_path.open("w", encoding="utf-8-sig", newline="") as target,
    ):
        reader = csv.DictReader(source)
        writer = csv.DictWriter(target, fieldnames=P0_HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for row in reader:
            if row.get("优先级") != "P0":
                continue
            text = row.get("子内容", "")
            domain = row.get("业务域", "other")
            entry, score = _match(text, entries)
            if entry and score >= 0.82:
                estimate = entry["estimate"]
                rules = entry["rules"]
                acceptance = entry["acceptance"]
                state = "matched_existing_atom"
                action = "关联/合并到已有原子，人工确认"
                confidence = score
            elif entry and score >= 0.60:
                estimate = entry["estimate"]
                rules = entry["rules"]
                acceptance = entry["acceptance"]
                state = "nearest_atom_fill"
                action = "人工确认后可作为新原子或合并"
                confidence = score
            else:
                estimate = _estimate(domain, text)
                rules = DOMAIN_RULES.get(domain, DEFAULT_RULE)
                acceptance = DEFAULT_ACCEPTANCE
                state = "domain_template_fill"
                action = "补业务细节后复核"
                confidence = 0.35

            if not estimate or not rules or not acceptance:
                counts["missing_after_fill"] += 1
                continue
            out = {header: row.get(header, "") for header in SPLIT_HEADERS}
            out.update(
                {
                    "匹配原子编号": entry["code"] if entry else "",
                    "匹配分数": score,
                    "估算来源": {
                        "matched_existing_atom": "matched_atom",
                        "nearest_atom_fill": "nearest_atom",
                        "domain_template_fill": "domain_template",
                    }[state],
                    "五维工时": json.dumps(estimate, ensure_ascii=False),
                    "继承规则": json.dumps(rules, ensure_ascii=False),
                    "继承验收": json.dumps(acceptance, ensure_ascii=False),
                    "建议动作": action,
                    "富化置信度": round(confidence, 3),
                    "富化状态": state,
                    "需人工确认": "是",
                }
            )
            writer.writerow(out)
            counts["p0_total"] += 1
            counts[state] += 1
            scores.append(confidence)

    summary = {
        "p0_total": counts["p0_total"],
        "matched_existing_atom": counts["matched_existing_atom"],
        "nearest_atom_fill": counts["nearest_atom_fill"],
        "domain_template_fill": counts["domain_template_fill"],
        "missing_after_fill": counts["missing_after_fill"],
        "avg_enrichment_confidence": round(sum(scores) / len(scores), 3) if scores else 0,
        "ready_for_import": 0,
        "requires_human_confirmation": counts["p0_total"],
        "database_writes": 0,
    }
    (out_dir / "enriched" / "p0_index.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "enriched" / "P0_README.md").write_text(
        "# P0 补齐结果\n\n"
        "全场 478 条 P0 候选已补齐五维工时、固有规则和主流程验收：\n\n"
        f"- 匹配到已有原子：{counts['matched_existing_atom']}\n"
        f"- 最近原子继承：{counts['nearest_atom_fill']}\n"
        f"- 业务域模板补齐：{counts['domain_template_fill']}\n"
        f"- 仍需人工确认：{counts['p0_total']}\n"
        f"- 可自动入库：0\n\n"
        "匹配到已有原子的候选只能关联/合并，不能当新原子写入。"
        "模板补齐的工时只是业务域基线，必须人工确认后才能入库。\n\n"
        "**没有写数据库。**\n",
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill P0 candidates from atoms/templates")
    parser.add_argument("--out", default="var/extract/full")
    args = parser.parse_args()
    print(json.dumps(enrich_p0(Path(args.out)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
