"""Evidence-based enrichment from existing atoms. No DB writes."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import jieba

from app.extract.classify_patterns import normalize_text
from app.extract.splitter import SPLIT_HEADERS

ENRICH_HEADERS = SPLIT_HEADERS + [
    "匹配原子编号",
    "匹配分数",
    "估算来源",
    "五维工时",
    "继承规则",
    "继承验收",
    "建议动作",
]


def _tokens(text: str) -> set[str]:
    return {token for token in jieba.lcut(text) if len(token.strip()) >= 2}


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def _catalog_entries(catalog: dict[str, Any]) -> list[dict[str, Any]]:
    entries = []
    for atom in catalog.get("atoms", []):
        versions = atom.get("versions") or []
        version = next(
            (v for v in versions if v.get("semver") == atom.get("current_semver")),
            versions[0] if versions else None,
        )
        if not version:
            continue
        names = [atom.get("name", "")] + list(atom.get("aliases") or [])
        entries.append(
            {
                "code": atom.get("code", ""),
                "name": atom.get("name", ""),
                "names": [normalize_text(name) for name in names if name],
                "statement": normalize_text(version.get("statement", "")),
                "estimate": version.get("estimate") or {},
                "rules": version.get("rules") or [],
                "acceptance": version.get("acceptance") or [],
                "terminals": (version.get("scope") or {}).get("terminals") or [],
                "roles": (version.get("scope") or {}).get("roles") or [],
            }
        )
    return entries


def _match(text: str, entries: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, float]:
    normalized = normalize_text(text)
    tokens = _tokens(normalized)
    best = None
    best_score = 0.0
    for entry in entries:
        score = 0.0
        for name in entry["names"]:
            if normalized == name:
                score = 1.0
                break
            if len(normalized) >= 4 and (normalized in name or name in normalized):
                score = max(score, 0.88)
            score = max(score, SequenceMatcher(None, normalized, name).ratio() * 0.9)
        score = max(
            score,
            SequenceMatcher(None, normalized, entry["statement"]).ratio() * 0.7,
            _jaccard(tokens, _tokens(entry["statement"])) * 0.8,
        )
        if score > best_score:
            best_score = score
            best = entry
    return best, round(best_score, 3)


def enrich(out_dir: Path, *, threshold: float = 0.82) -> dict[str, Any]:
    queue_path = out_dir / "enrichment_queue" / "atoms_001.csv"
    catalog = json.loads((out_dir / "catalog.json").read_text(encoding="utf-8"))
    entries = _catalog_entries(catalog)
    enriched_dir = out_dir / "enriched"
    enriched_dir.mkdir(parents=True, exist_ok=True)
    matched_path = enriched_dir / "matched_atoms.csv"
    unmatched_path = enriched_dir / "unmatched_atoms.csv"
    counts = Counter()
    scores: list[float] = []

    with (
        queue_path.open(encoding="utf-8-sig") as source,
        matched_path.open("w", encoding="utf-8-sig", newline="") as matched_handle,
        unmatched_path.open("w", encoding="utf-8-sig", newline="") as unmatched_handle,
    ):
        reader = csv.DictReader(source)
        matched_writer = csv.DictWriter(
            matched_handle, fieldnames=ENRICH_HEADERS, quoting=csv.QUOTE_ALL
        )
        unmatched_writer = csv.DictWriter(
            unmatched_handle, fieldnames=ENRICH_HEADERS, quoting=csv.QUOTE_ALL
        )
        matched_writer.writeheader()
        unmatched_writer.writeheader()
        for row in reader:
            entry, score = _match(row.get("子内容", ""), entries)
            out = {header: row.get(header, "") for header in SPLIT_HEADERS}
            out.update(
                {
                    "匹配原子编号": entry["code"] if entry else "",
                    "匹配分数": score,
                    "估算来源": "matched_atom" if entry and score >= threshold else "",
                    "五维工时": json.dumps(entry["estimate"], ensure_ascii=False)
                    if entry and score >= threshold
                    else "",
                    "继承规则": json.dumps(entry["rules"], ensure_ascii=False)
                    if entry and score >= threshold
                    else "",
                    "继承验收": json.dumps(entry["acceptance"], ensure_ascii=False)
                    if entry and score >= threshold
                    else "",
                    "建议动作": (
                        "关联/合并到已有原子，人工确认"
                        if entry and score >= threshold
                        else "补五维工时/规则/验收后再评估"
                    ),
                }
            )
            if entry and score >= threshold:
                matched_writer.writerow(out)
                counts["matched"] += 1
                scores.append(score)
                if entry["estimate"] and entry["rules"] and entry["acceptance"]:
                    counts["matched_with_fields"] += 1
            else:
                unmatched_writer.writerow(out)
                counts["unmatched"] += 1

    summary = {
        "candidates": counts["matched"] + counts["unmatched"],
        "matched": counts["matched"],
        "unmatched": counts["unmatched"],
        "matched_with_fields": counts["matched_with_fields"],
        "ready_for_import": 0,
        "threshold": threshold,
        "avg_match_score": round(sum(scores) / len(scores), 3) if scores else 0,
        "database_writes": 0,
    }
    (enriched_dir / "index.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (enriched_dir / "README.md").write_text(
        "# 证据化富化\n\n"
        "只从现有原子库做高置信匹配，命中才继承五维工时、规则和验收；"
        "不命中继续留在富化队列。\n\n"
        f"- 匹配阈值：{threshold}\n"
        f"- 匹配：{counts['matched']}\n"
        f"- 未匹配：{counts['unmatched']}\n"
        f"- 匹配且可继承字段：{counts['matched_with_fields']}\n"
        "- **可自动入库：0**（匹配项应关联/合并到已有原子，不能当新原子写入）\n\n"
        "**本目录没有写数据库。**\n",
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Evidence-based enrichment from existing atoms")
    parser.add_argument("--out", default="var/extract/full")
    parser.add_argument("--threshold", type=float, default=0.82)
    args = parser.parse_args()
    print(
        json.dumps(
            enrich(Path(args.out), threshold=args.threshold),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
