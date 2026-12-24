"""Fill priority candidate fields from matched atoms or conservative domain templates."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.extract.enrich import _catalog_entries, _match
from app.extract.p0_enrich import (
    DEFAULT_ACCEPTANCE,
    DOMAIN_RULES,
    _estimate,
)
from app.extract.p0_enrich import (
    P0_HEADERS as FILL_HEADERS,
)
from app.extract.splitter import SPLIT_HEADERS


def _fill_values(
    entry: dict[str, Any] | None, score: float, domain: str, text: str
) -> tuple[Any, Any, Any, str, str, float]:
    if entry and score >= 0.82:
        return (
            entry["estimate"],
            entry["rules"],
            entry["acceptance"],
            "matched_existing_atom",
            "关联/合并到已有原子，人工确认",
            score,
        )
    if entry and score >= 0.60:
        return (
            entry["estimate"],
            entry["rules"],
            entry["acceptance"],
            "nearest_atom_fill",
            "人工确认后可作为新原子或合并",
            score,
        )
    return (
        _estimate(domain, text),
        DOMAIN_RULES.get(domain, ["前置条件满足后执行"]),
        DEFAULT_ACCEPTANCE,
        "domain_template_fill",
        "补业务细节后复核",
        0.35,
    )


def enrich_priorities(out_dir: Path, priorities: set[str]) -> dict[str, Any]:
    catalog = json.loads((out_dir / "catalog.json").read_text(encoding="utf-8"))
    entries = _catalog_entries(catalog)
    queue_path = out_dir / "enrichment_queue" / "atoms_001.csv"
    suffix = "-".join(sorted(priorities)).lower()
    out_path = out_dir / "enriched" / f"{suffix}_filled.csv"
    index_path = out_dir / "enriched" / f"{suffix}_index.json"
    readme_path = out_dir / "enriched" / f"{suffix.upper()}_README.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    scores: list[float] = []

    with (
        queue_path.open(encoding="utf-8-sig") as source,
        out_path.open("w", encoding="utf-8-sig", newline="") as target,
    ):
        reader = csv.DictReader(source)
        writer = csv.DictWriter(target, fieldnames=FILL_HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for row in reader:
            if row.get("优先级") not in priorities:
                continue
            text = row.get("子内容", "")
            domain = row.get("业务域", "other")
            entry, score = _match(text, entries)
            estimate, rules, acceptance, state, action, confidence = _fill_values(
                entry, score, domain, text
            )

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
            counts["total"] += 1
            counts[state] += 1
            scores.append(confidence)

    summary = {
        "priorities": sorted(priorities),
        "total": counts["total"],
        "matched_existing_atom": counts["matched_existing_atom"],
        "nearest_atom_fill": counts["nearest_atom_fill"],
        "domain_template_fill": counts["domain_template_fill"],
        "missing_after_fill": counts["missing_after_fill"],
        "avg_enrichment_confidence": round(sum(scores) / len(scores), 3) if scores else 0,
        "ready_for_import": 0,
        "requires_human_confirmation": counts["total"],
        "database_writes": 0,
    }
    index_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    readme_path.write_text(
        f"# {'/'.join(sorted(priorities))} 补齐结果\n\n"
        f"- 候选：{counts['total']}\n"
        f"- 匹配已有原子：{counts['matched_existing_atom']}\n"
        f"- 最近原子继承：{counts['nearest_atom_fill']}\n"
        f"- 业务域模板补齐：{counts['domain_template_fill']}\n"
        f"- 需人工确认：{counts['total']}\n"
        "- 可自动入库：0\n\n"
        "匹配已有原子的只能关联/合并；模板工时/规则/验收必须人工确认。\n\n"
        "**没有写数据库。**\n",
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill priority candidates")
    parser.add_argument("--out", default="var/extract/full")
    parser.add_argument("--priorities", default="P1")
    args = parser.parse_args()
    priorities = {value.strip() for value in args.priorities.split(",") if value.strip()}
    print(
        json.dumps(
            enrich_priorities(Path(args.out), priorities),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
