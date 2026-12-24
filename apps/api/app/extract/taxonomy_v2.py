"""V2 four-axis taxonomy for atom families.

Axes:
1. business domain
2. capability domain + subdomain
3. industry (multi-label, primary first)
4. requirement type

The input is the classified family catalog.  The output keeps the existing
foundation/general/rejected status and adds the four axes.  No database access.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from app.extract.taxonomy_v2_rules import (
    BASE_MAP,
    CAPABILITY_TREE,
    GENERIC_RULES,
    HEADERS,
    INDUSTRY_RULES,
    REFINEMENTS,
    REQ_TYPE_RULES,
)


def _refine(category: str, text: str) -> tuple[tuple[str, str, str], str, str]:
    for rule_category, pattern, target in REFINEMENTS:
        if rule_category == category and pattern.search(text):
            return target, f"keyword:{pattern.pattern[:24]}", "high"
    base = BASE_MAP.get(category, BASE_MAP["未分类"])
    if base[0] == "未分类":
        for pattern, target in GENERIC_RULES:
            if pattern.search(text):
                return target, f"generic:{pattern.pattern[:20]}", "low"
    confidence = "low" if category == "未分类" else "medium"
    return base, f"v1:{category}", confidence


def _industries(text: str) -> list[str]:
    found = [name for name, pattern in INDUSTRY_RULES if pattern.search(text)]
    return found or ["通用"]


def _requirement_type(text: str) -> str:
    for name, pattern in REQ_TYPE_RULES:
        if pattern.search(text):
            return name
    return "功能"


def _mapping(row: dict[str, str]) -> dict[str, str]:
    category = row.get("分类", "")
    text = " ".join(
        [
            row.get("代表陈述", ""),
            row.get("模块路径", ""),
        ]
    )
    (domain, capability, subcapability), basis, confidence = _refine(category, text)
    industries = _industries(text)
    return {
        "v2业务域": domain,
        "v2能力域": capability,
        "v2能力子域": subcapability,
        "v2行业": industries[0],
        "v2行业标签": "、".join(industries),
        "v2需求类型": _requirement_type(text),
        "v2分类依据": basis,
        "v2置信度": confidence,
    }


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)


def build_v2(families_path: Path, out_dir: Path) -> dict[str, Any]:
    rows = list(csv.DictReader(families_path.open(encoding="utf-8-sig")))
    mapped: list[dict[str, Any]] = []
    for row in rows:
        item = {
            "族ID": row.get("族ID", ""),
            "族名称": row.get("族名称", ""),
            "v1业务域": row.get("业务域", ""),
            "v1分类": row.get("分类", ""),
            "v1动作": row.get("动作", ""),
            "代表陈述": row.get("代表陈述", ""),
            "模块路径": row.get("模块路径", ""),
            "角色": row.get("角色", ""),
            "终端": row.get("终端", ""),
            "成员数": row.get("成员数", ""),
            "证据总数": row.get("证据总数", ""),
            "分类状态": row.get("分类状态", ""),
            **_mapping(row),
        }
        mapped.append(item)

    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "families_v2.csv", HEADERS, mapped)

    clean = [row for row in mapped if row["分类状态"] in {"基石", "通用"}]
    foundation = [row for row in mapped if row["分类状态"] == "基石"]
    general = [row for row in mapped if row["分类状态"] == "通用"]
    _write_csv(out_dir / "foundation_atoms_v2.csv", HEADERS, foundation)
    _write_csv(out_dir / "general_atoms_v2.csv", HEADERS, general)
    _write_csv(out_dir / "clean_atoms_v2.csv", HEADERS, clean)

    capability_counts: dict[tuple[str, str, str], Counter[str]] = defaultdict(Counter)
    domain_counts: Counter[str] = Counter()
    industry_counts: Counter[str] = Counter()
    requirement_counts: Counter[str] = Counter()
    for row in mapped:
        key = (row["v2业务域"], row["v2能力域"], row["v2能力子域"])
        capability_counts[key]["families"] += 1
        capability_counts[key]["members"] += int(row["成员数"] or 0)
        capability_counts[key][row["分类状态"]] += 1
        domain_counts[row["v2业务域"]] += 1
        industry_counts[row["v2行业"]] += 1
        requirement_counts[row["v2需求类型"]] += 1
    capability_rows = []
    for (domain, capability, subcapability), counts in sorted(capability_counts.items()):
        capability_rows.append(
            {
                "v2业务域": domain,
                "v2能力域": capability,
                "v2能力子域": subcapability,
                "族数": counts["families"],
                "成员数": counts["members"],
                "基石": counts["基石"],
                "通用": counts["通用"],
                "淘汰": counts["淘汰"],
            }
        )
    _write_csv(
        out_dir / "capability_summary.csv",
        [
            "v2业务域",
            "v2能力域",
            "v2能力子域",
            "族数",
            "成员数",
            "基石",
            "通用",
            "淘汰",
        ],
        capability_rows,
    )
    _write_csv(
        out_dir / "domain_summary.csv",
        ["v2业务域", "族数"],
        [{"v2业务域": key, "族数": value} for key, value in sorted(domain_counts.items())],
    )
    _write_csv(
        out_dir / "industry_summary.csv",
        ["v2行业", "族数"],
        [{"v2行业": key, "族数": value} for key, value in sorted(industry_counts.items())],
    )
    _write_csv(
        out_dir / "requirement_type_summary.csv",
        ["v2需求类型", "族数"],
        [{"v2需求类型": key, "族数": value} for key, value in sorted(requirement_counts.items())],
    )
    (out_dir / "capability_tree.json").write_text(
        json.dumps(CAPABILITY_TREE, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    manifest = {
        "families": len(mapped),
        "clean": len(clean),
        "foundation": len(foundation),
        "general": len(general),
        "domains": len(domain_counts),
        "capability_l1": len({key[1] for key in capability_counts}),
        "capability_l2": len(capability_counts),
        "industries": len(industry_counts),
        "requirement_types": len(requirement_counts),
        "database_writes": 0,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Build v2 four-axis taxonomy")
    parser.add_argument(
        "--families",
        default="var/extract/full/families/families_classified.csv",
    )
    parser.add_argument("--out", default="var/extract/full/taxonomy_v2")
    args = parser.parse_args()
    print(
        json.dumps(
            build_v2(Path(args.families), Path(args.out)),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
