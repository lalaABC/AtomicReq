"""Merge semantic classification review into the family catalog.

The review queue returns keep/reject rows with corrected domain/category/action.
This module applies those corrections, recomputes the four foundation buckets
and rewrites the taxonomy counts.  No database access.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from app.extract.review_merge_helpers import load_reviews, merge_family, write_buckets
from app.extract.taxonomy_tables import build_tables, write_tables


def _load_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def merge(
    families_path: Path,
    classified_path: Path,
    review_dir: Path,
    out_dir: Path,
) -> dict[str, Any]:
    families = _load_csv(families_path)
    classified = {row["族ID"]: row for row in _load_csv(classified_path)}
    reviewed_keep, reviewed_reject = load_reviews(review_dir)

    merged: list[dict[str, Any]] = []
    for family in families:
        merged.append(
            merge_family(family, classified.get(family["族ID"]), reviewed_keep, reviewed_reject)
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    base_fields = list(families[0].keys()) if families else []
    write_buckets(out_dir, base_fields, merged)

    action_rows, tree, category_rows, domain_rows = build_tables(merged)
    write_tables(out_dir, action_rows, tree, category_rows, domain_rows)

    manifest = {
        "families": len(merged),
        "review_keep": len(reviewed_keep),
        "review_reject": len(reviewed_reject),
        "foundation": sum(1 for row in merged if row["分类状态"] == "基石"),
        "general": sum(1 for row in merged if row["分类状态"] == "通用"),
        "review": sum(1 for row in merged if row["分类状态"] == "复核"),
        "rejected": sum(1 for row in merged if row["分类状态"] == "淘汰"),
        "foundation_members": sum(
            int(row.get("成员数") or 0) for row in merged if row["分类状态"] == "基石"
        ),
        "general_members": sum(
            int(row.get("成员数") or 0) for row in merged if row["分类状态"] == "通用"
        ),
        "review_members": sum(
            int(row.get("成员数") or 0) for row in merged if row["分类状态"] == "复核"
        ),
        "rejected_members": sum(
            int(row.get("成员数") or 0) for row in merged if row["分类状态"] == "淘汰"
        ),
        "database_writes": 0,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge classification review")
    parser.add_argument("--families", default="var/extract/full/families/families_all.csv")
    parser.add_argument(
        "--classified",
        default="var/extract/full/families/families_classified.csv",
    )
    parser.add_argument(
        "--review-dir",
        default="var/extract/full/families/review_queue",
    )
    parser.add_argument("--out", default="var/extract/full/families")
    args = parser.parse_args()
    print(
        json.dumps(
            merge(
                Path(args.families),
                Path(args.classified),
                Path(args.review_dir),
                Path(args.out),
            ),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
