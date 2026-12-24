"""Shared taxonomy aggregation and CSV output for the extraction pipeline."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ACTION_FIELDS = ["业务域", "分类", "动作", "族数", "成员数", "基石", "通用", "复核", "淘汰"]
CATEGORY_FIELDS = ["业务域", "分类", "族数", "成员数", "基石", "通用", "复核", "淘汰"]
DOMAIN_FIELDS = ["业务域", "分类数", "族数", "成员数", "基石", "通用", "复核", "淘汰"]


def build_tables(
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    taxonomy: dict[tuple[str, str, str], Counter[str]] = defaultdict(Counter)
    for row in rows:
        key = (row["业务域"], row["分类"], row["动作"])
        taxonomy[key]["families"] += 1
        taxonomy[key]["members"] += int(row.get("成员数") or 0)
        taxonomy[key][row["分类状态"]] += 1

    action_rows = []
    tree: dict[str, Any] = {}
    domain_counts: dict[str, Counter[str]] = defaultdict(Counter)
    category_counts: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    for (domain, category, action), counts in sorted(taxonomy.items()):
        action_rows.append(
            {
                "业务域": domain,
                "分类": category,
                "动作": action,
                "族数": counts["families"],
                "成员数": counts["members"],
                "基石": counts["基石"],
                "通用": counts["通用"],
                "复核": counts["复核"],
                "淘汰": counts["淘汰"],
            }
        )
        for target in (domain_counts[domain], category_counts[(domain, category)]):
            target["families"] += counts["families"]
            target["members"] += counts["members"]
            target["基石"] += counts["基石"]
            target["通用"] += counts["通用"]
            target["复核"] += counts["复核"]
            target["淘汰"] += counts["淘汰"]
        tree.setdefault(domain, {}).setdefault(category, {})[action] = {
            "families": counts["families"],
            "members": counts["members"],
            "foundation": counts["基石"],
            "general": counts["通用"],
            "review": counts["复核"],
            "rejected": counts["淘汰"],
        }

    category_rows = [
        {
            "业务域": domain,
            "分类": category,
            "族数": counts["families"],
            "成员数": counts["members"],
            "基石": counts["基石"],
            "通用": counts["通用"],
            "复核": counts["复核"],
            "淘汰": counts["淘汰"],
        }
        for (domain, category), counts in sorted(category_counts.items())
    ]
    domain_rows = [
        {
            "业务域": domain,
            "分类数": sum(1 for key in category_counts if key[0] == domain),
            "族数": counts["families"],
            "成员数": counts["members"],
            "基石": counts["基石"],
            "通用": counts["通用"],
            "复核": counts["复核"],
            "淘汰": counts["淘汰"],
        }
        for domain, counts in sorted(domain_counts.items())
    ]
    return action_rows, tree, category_rows, domain_rows


def _write_csv(out_dir: Path, name: str, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with (out_dir / name).open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)


def write_tables(
    out_dir: Path,
    action_rows: list[dict[str, Any]],
    tree: dict[str, Any],
    category_rows: list[dict[str, Any]],
    domain_rows: list[dict[str, Any]],
) -> None:
    _write_csv(out_dir, "taxonomy_actions.csv", ACTION_FIELDS, action_rows)
    _write_csv(out_dir, "taxonomy_categories.csv", CATEGORY_FIELDS, category_rows)
    _write_csv(out_dir, "taxonomy.csv", CATEGORY_FIELDS, category_rows)
    _write_csv(out_dir, "taxonomy_domains.csv", DOMAIN_FIELDS, domain_rows)
    (out_dir / "taxonomy.json").write_text(
        json.dumps(tree, ensure_ascii=False, indent=2), encoding="utf-8"
    )
