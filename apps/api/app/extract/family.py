"""Aggregate canonical atoms into families and variants.

Input is the machine canonical catalog.  The output is a three-level view:

- family: business domain + category + action, e.g. 账号 / 登录 / 登录
- atom: one representative atom per family with completed fields
- variants: values found in the family (login method, payment method,
  terminal, role, order status, ...)
This is still a read-only extraction stage.  No database access.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.extract.family_assembly import _append_family
from app.extract.family_patterns import _HEADERS
from app.extract.family_rules import _family_key


def build_families(
    canonical_path: Path,
    curated_path: Path,
    out_dir: Path,
) -> dict[str, Any]:
    curated_ids = {row["规范ID"] for row in csv.DictReader(curated_path.open(encoding="utf-8-sig"))}
    groups: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    total = 0
    with canonical_path.open(encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            total += 1
            groups[_family_key(row)].append(row)

    family_rows: list[dict[str, Any]] = []
    variant_records: list[dict[str, Any]] = []
    members_path = out_dir / "family_members.jsonl.gz"
    out_dir.mkdir(parents=True, exist_ok=True)
    with gzip.open(members_path, "wt", encoding="utf-8") as members:
        for (domain, category, action), rows in groups.items():
            family_id = _append_family(
                domain, category, action, rows, curated_ids, family_rows, variant_records
            )
            for row in rows:
                members.write(
                    json.dumps(
                        {
                            "family_id": family_id,
                            "id": row.get("规范ID", ""),
                            "statement": row.get("原子陈述", ""),
                            "role": row.get("角色", ""),
                            "terminal": row.get("终端", ""),
                            "module": row.get("模块路径", ""),
                            "quality": row.get("质量分", ""),
                            "evidence": row.get("证据数", ""),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )

    family_rows.sort(key=lambda row: (row["业务域"], row["分类"], row["动作"]))
    with (out_dir / "families_all.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=_HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(family_rows)
    gold = [row for row in family_rows if row["复核状态"] in {"gold", "curated_seed"}]
    ready = [row for row in family_rows if row["复核状态"] != "needs_review"]
    review = [row for row in family_rows if row["复核状态"] == "needs_review"]
    for name, rows in (
        ("families_gold.csv", gold),
        ("families_ready.csv", ready),
        ("families_review.csv", review),
    ):
        with (out_dir / name).open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=_HEADERS, quoting=csv.QUOTE_ALL)
            writer.writeheader()
            writer.writerows(rows)
    with (out_dir / "variants.jsonl").open("w", encoding="utf-8") as handle:
        for record in variant_records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    manifest = {
        "canonical_atoms": total,
        "families": len(family_rows),
        "gold": len(gold),
        "ready_for_review": len(ready),
        "needs_review": len(review),
        "multi_member_families": sum(1 for row in family_rows if row["成员数"] > 1),
        "members_in_multi_families": sum(row["成员数"] for row in family_rows if row["成员数"] > 1),
        "curated_seed_families": sum(1 for row in family_rows if row["复核状态"] == "curated_seed"),
        "database_writes": 0,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Aggregate canonical atoms into families")
    parser.add_argument("--canonical", default="var/extract/full/canonical/all_atoms.csv")
    parser.add_argument("--curated", default="var/extract/full/curated/curated_atoms_final.csv")
    parser.add_argument("--out", default="var/extract/full/families")
    args = parser.parse_args()
    print(
        json.dumps(
            build_families(Path(args.canonical), Path(args.curated), Path(args.out)),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
