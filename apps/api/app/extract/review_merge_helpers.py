"""Per-family review application and bucket output for `review_merge`."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from app.extract.family_patterns import _CATEGORY_DOMAIN
from app.extract.taxonomy_rules import BASE_CATEGORIES, STATUS

EXTRA_FIELDS = ["分类状态", "分类原因", "分类路径"]
BUCKET_FILES = {
    "基石": "foundation_atoms.csv",
    "通用": "general_atoms.csv",
    "复核": "review_atoms.csv",
    "淘汰": "rejected_families.csv",
}


def load_reviews(review_dir: Path) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    reviewed_keep: dict[str, dict[str, str]] = {}
    reviewed_reject: dict[str, str] = {}
    for path in sorted(review_dir.glob("reviewed_*.csv")):
        with path.open(encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                if row["decision"] == "keep":
                    reviewed_keep[row["id"]] = row
                else:
                    reviewed_reject[row["id"]] = row.get("reason", "manual_reject")
    return reviewed_keep, reviewed_reject


def _status_for(domain: str, category: str, action: str) -> tuple[str, str]:
    if category in BASE_CATEGORIES:
        return "foundation", "manual_review"
    return "general", "manual_review"


def _reviewed_family(
    family: dict[str, Any], row: dict[str, str]
) -> tuple[dict[str, Any], str, str, str]:
    category = row["category"]
    action = row["action"]
    domain = _CATEGORY_DOMAIN.get(category, row["domain"])
    status_key, reason = _status_for(domain, category, action)
    family_name = category if category == action else f"{action}{category}"
    reviewed = {
        **family,
        "业务域": domain,
        "分类": category,
        "动作": action,
        "代表陈述": row["statement"],
        "模块路径": row["module"],
        "角色": row["role"],
        "终端": row["terminal"],
        "族名称": family_name,
        "复核原因": "manual_review",
    }
    path = f"{domain} / {category} / {action} / {family_name}"
    return reviewed, STATUS[status_key], reason, path


def merge_family(
    family: dict[str, Any],
    base: dict[str, str] | None,
    reviewed_keep: dict[str, dict[str, str]],
    reviewed_reject: dict[str, str],
) -> dict[str, Any]:
    family_id = family["族ID"]
    if base is None:
        status, reason = "review", "unclassified"
        path = f"{family['业务域']} / {family['分类']} / {family['动作']} / {family['族名称']}"
    else:
        status, reason = base["分类状态"], base["分类原因"]
        path = base["分类路径"]
        if status == "复核" and reason == "action_category_mismatch":
            if base["分类"] in BASE_CATEGORIES:
                status, reason = "基石", "action_fixed"
            else:
                status, reason = "通用", "action_fixed"

    if family_id in reviewed_reject:
        status, reason = "淘汰", "manual_reject"
    elif family_id in reviewed_keep:
        family, status, reason, path = _reviewed_family(family, reviewed_keep[family_id])

    return {**family, "分类状态": status, "分类原因": reason, "分类路径": path}


def write_buckets(out_dir: Path, base_fields: list[str], merged: list[dict[str, Any]]) -> None:
    fields = ["原子ID"] + base_fields + EXTRA_FIELDS
    buckets: dict[str, list[dict[str, Any]]] = {status: [] for status in BUCKET_FILES}
    for row in merged:
        buckets[row["分类状态"]].append(row)

    with (out_dir / "families_classified.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(
            handle, fieldnames=base_fields + EXTRA_FIELDS, quoting=csv.QUOTE_ALL
        )
        writer.writeheader()
        writer.writerows(merged)

    for status, name in BUCKET_FILES.items():
        with (out_dir / name).open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, quoting=csv.QUOTE_ALL)
            writer.writeheader()
            for row in buckets[status]:
                writer.writerow({"原子ID": row["族ID"], **row})
