from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from typing import Any

from app.extract.splitter import SPLIT_HEADERS

QUEUE_HEADERS = SPLIT_HEADERS + ["质量分", "缺失字段", "优先级"]
MISSING = ["five_dim_estimate", "rules", "acceptance"]


def write_atom_queue(staging: Path, queue_path: Path) -> tuple[Counter, Counter, Counter]:
    counts = Counter()
    missing_counts = Counter()
    priorities = Counter()
    atom_path = staging / "ready" / "atom_001.csv"
    with (
        atom_path.open(encoding="utf-8-sig") as src,
        queue_path.open("w", encoding="utf-8-sig", newline="") as dst,
    ):
        writer = csv.DictWriter(dst, fieldnames=QUEUE_HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for row in csv.DictReader(src):
            counts["review_ready_atoms"] += 1
            for field in MISSING:
                missing_counts[field] += 1
            priority = priority_for(row)
            priorities[priority] += 1
            output = {header: row.get(header, "") for header in SPLIT_HEADERS}
            output.update(
                {
                    "质量分": row.get("质量分", ""),
                    "缺失字段": "、".join(MISSING),
                    "优先级": priority,
                }
            )
            writer.writerow(output)
    return counts, missing_counts, priorities


def priority_for(row: dict[str, Any]) -> str:
    domain = (row.get("业务域") or "").strip()
    score = row.get("质量分") or "0"
    try:
        value = float(score)
    except (TypeError, ValueError):
        value = 0.0
    if domain in {"account", "trade", "payment", "settlement", "content"}:
        return "P0" if value >= 0.9 else "P1"
    if domain in {"other", ""}:
        return "P3"
    return "P2"


def count_ready(staging: Path, counts: Counter) -> None:
    for kind in ("business_rule", "process_step"):
        path = staging / "ready" / f"{kind}_001.csv"
        if path.exists():
            with path.open(encoding="utf-8-sig") as handle:
                counts[f"review_ready_{kind}"] = sum(1 for _ in csv.DictReader(handle))


def read_enriched(out_dir: Path) -> tuple[dict[str, dict[str, Any]], Counter, dict[str, int]]:
    priority_stats: dict[str, dict[str, Any]] = {}
    missing = Counter()
    totals = {"fields_complete": 0, "human": 0, "matched": 0, "nearest": 0, "template": 0}
    for path in sorted((out_dir / "enriched").glob("p*_filled.csv")):
        key = path.stem.split("_")[0].upper()
        stats = {
            "total": 0,
            "fields_complete": 0,
            "matched_existing_atom": 0,
            "nearest_atom_fill": 0,
            "domain_template_fill": 0,
            "ready_for_import": 0,
            "requires_human_confirmation": 0,
        }
        with path.open(encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                stats["total"] += 1
                if row.get("五维工时") and row.get("继承规则") and row.get("继承验收"):
                    stats["fields_complete"] += 1
                for field, column in zip(
                    MISSING, ("五维工时", "继承规则", "继承验收"), strict=True
                ):
                    if not row.get(column):
                        missing[field] += 1
                state = row.get("富化状态", "")
                if state in stats:
                    stats[state] += 1
                stats["requires_human_confirmation"] += 1
        priority_stats[key] = stats
        totals["fields_complete"] += stats["fields_complete"]
        totals["human"] += stats["requires_human_confirmation"]
        totals["matched"] += stats["matched_existing_atom"]
        totals["nearest"] += stats["nearest_atom_fill"]
        totals["template"] += stats["domain_template_fill"]
    return priority_stats, missing, totals
