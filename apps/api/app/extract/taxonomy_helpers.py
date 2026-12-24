"""Row-level helpers for the family taxonomy pass."""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.extract.taxonomy_rules import STATUS, classify_row

EXTRA_FIELDS = ["分类状态", "分类原因", "分类路径"]


def classify_rows(
    rows: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    classified: list[dict[str, Any]] = []
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        status, reason = classify_row(row)
        path = (
            f"{row.get('业务域', '')} / {row.get('分类', '')} / "
            f"{row.get('动作', '')} / {row.get('族名称', '')}"
        )
        item = {
            **row,
            "分类状态": STATUS[status],
            "分类原因": reason,
            "分类路径": path,
        }
        classified.append(item)
        buckets[status].append(item)
    return classified, buckets


def _write_csv(
    out_dir: Path,
    name: str,
    fieldnames: list[str],
    rows: list[dict[str, Any]],
    atom_alias: bool,
) -> None:
    with (out_dir / name).open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for item in rows:
            if atom_alias:
                writer.writerow({"原子ID": item.get("族ID", ""), **item})
            else:
                writer.writerow(item)


def write_buckets(
    out_dir: Path,
    headers: list[str],
    classified: list[dict[str, Any]],
    buckets: dict[str, list[dict[str, Any]]],
) -> None:
    fields = headers + EXTRA_FIELDS
    _write_csv(out_dir, "families_classified.csv", fields, classified, atom_alias=False)
    _write_csv(
        out_dir, "foundation_atoms.csv", ["原子ID"] + fields, buckets["foundation"], atom_alias=True
    )
    _write_csv(
        out_dir, "general_atoms.csv", ["原子ID"] + fields, buckets["general"], atom_alias=True
    )
    _write_csv(out_dir, "review_atoms.csv", ["原子ID"] + fields, buckets["review"], atom_alias=True)
    _write_csv(out_dir, "rejected_families.csv", fields, buckets["rejected"], atom_alias=False)
