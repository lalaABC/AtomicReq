"""Pre-import gate. This module is read-only: it never imports the database or writes DB rows."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.extract.import_gate_helpers import count_ready, read_enriched, write_atom_queue


def build_gate(out_dir: Path) -> dict[str, Any]:
    staging = out_dir / "staging"
    queue_dir = out_dir / "enrichment_queue"
    queue_dir.mkdir(parents=True, exist_ok=True)
    counts = Counter()

    queue_path = queue_dir / "atoms_001.csv"
    queue_counts, missing_counts, priorities = write_atom_queue(staging, queue_path)
    counts.update(queue_counts)
    count_ready(staging, counts)
    priority_stats, enrichment_missing, totals = read_enriched(out_dir)
    total_fields = totals["fields_complete"]
    total_human = totals["human"]
    total_matched = totals["matched"]
    total_nearest = totals["nearest"]
    total_template = totals["template"]

    p0: dict[str, Any] = {
        "total": 0,
        "fields_complete": 0,
        "matched_existing_atom": 0,
        "nearest_atom_fill": 0,
        "domain_template_fill": 0,
        "ready_for_import": 0,
        "requires_human_confirmation": 0,
    }
    p0.update(priority_stats.get("P0", {}))
    p0["note"] = (
        "Matched existing atoms must be linked/merged, not inserted; "
        "template estimates still require human confirmation."
    )

    atom_blocked = [
        "requires_human_confirmation",
        "matched_existing_atom_requires_link_merge",
        "template_estimates_need_confirmation",
    ]
    if any(enrichment_missing.values()):
        atom_blocked = ["missing_five_dim_estimate", "missing_rules", "missing_acceptance"]

    gate = {
        "rule": (
            "No database import until five-dim estimate, intrinsic rules "
            "and acceptance criteria are present."
        ),
        "counts": dict(counts),
        "missing_fields": {
            field: enrichment_missing.get(field, 0)
            for field in ("five_dim_estimate", "rules", "acceptance")
        },
        "staging_missing_fields": dict(missing_counts),
        "priority": dict(priorities),
        "blocked_reasons": {
            "atom": atom_blocked,
            "business_rule": ["business_rule table not built yet"],
            "process_step": ["business_process tables not built yet"],
        },
        "p0": p0,
        "priorities": priority_stats,
        "totals": {
            "fields_complete": total_fields,
            "matched_existing_atom": total_matched,
            "nearest_atom_fill": total_nearest,
            "domain_template_fill": total_template,
            "requires_human_confirmation": total_human,
            "ready_for_import": 0,
        },
        "ready_for_import": 0,
        "import_ready_atoms": 0,
        "database_writes": 0,
    }
    (out_dir / "import_gate.json").write_text(
        json.dumps(gate, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "IMPORT_POLICY.md").write_text(
        "# 入库门禁\n\n"
        "**当前没有任何候选进入数据库。**\n\n"
        "原子入库必须同时满足：\n\n"
        "- 正文、模块、终端、角色\n"
        "- 五维工时（产品/设计/前端/后端/测试）\n"
        "- 固有业务规则\n"
        "- 至少一条主流程验收准则\n"
        "- 质量门禁通过且人工确认\n\n"
        f"当前 review-ready 原子 {total_human} 条已全部补齐五维工时、规则和验收"
        f"（字段缺失 {sum(enrichment_missing.values())} 条），"
        "但仍然 `import_ready_atoms = 0`：\n\n"
        f"- {total_matched} 条匹配到已有原子，只能走关联/合并，不能重复插入。\n"
        f"- {total_nearest + total_template} 条未匹配候选的工时来自最近原子或业务域模板，"
        "必须人工确认。\n"
        "- `database_writes` 始终为 0。\n\n"
        "规则和流程步骤也暂不入库：`business_rule`、`business_process` 表尚未进入实施阶段。\n",
        encoding="utf-8",
    )
    return gate


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only pre-import gate")
    parser.add_argument("--out", default="var/extract/full")
    args = parser.parse_args()
    print(json.dumps(build_gate(Path(args.out)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
