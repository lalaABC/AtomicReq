"""Classify every atom family into foundation / general / review / rejected.

This is the final read-only foundation pass before any database import.  It
does not add new extraction logic; it applies a controlled taxonomy and writes
one unambiguous bucket for every family.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from app.extract.taxonomy_helpers import classify_rows, write_buckets
from app.extract.taxonomy_rules import BASE_CATEGORIES, STATUS, classify_row
from app.extract.taxonomy_tables import build_tables, write_tables

__all__ = ["BASE_CATEGORIES", "STATUS", "build_taxonomy", "classify_row"]


def build_taxonomy(families_path: Path, out_dir: Path) -> dict[str, Any]:
    rows = list(csv.DictReader(families_path.open(encoding="utf-8-sig")))
    headers = list(rows[0].keys()) if rows else []

    classified, buckets = classify_rows(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_buckets(out_dir, headers, classified, buckets)

    action_rows, tree, category_rows, domain_rows = build_tables(classified)
    write_tables(out_dir, action_rows, tree, category_rows, domain_rows)

    manifest = {
        "families": len(rows),
        "foundation": len(buckets["foundation"]),
        "general": len(buckets["general"]),
        "review": len(buckets["review"]),
        "rejected": len(buckets["rejected"]),
        "foundation_members": sum(int(row.get("成员数") or 0) for row in buckets["foundation"]),
        "general_members": sum(int(row.get("成员数") or 0) for row in buckets["general"]),
        "review_members": sum(int(row.get("成员数") or 0) for row in buckets["review"]),
        "rejected_members": sum(int(row.get("成员数") or 0) for row in buckets["rejected"]),
        "taxonomy_action_nodes": len(action_rows),
        "taxonomy_category_nodes": len(category_rows),
        "taxonomy_domain_nodes": len(domain_rows),
        "database_writes": 0,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Classify atom families into foundation buckets")
    parser.add_argument("--families", default="var/extract/full/families/families_all.csv")
    parser.add_argument("--out", default="var/extract/full/families")
    args = parser.parse_args()
    print(
        json.dumps(
            build_taxonomy(Path(args.families), Path(args.out)),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
