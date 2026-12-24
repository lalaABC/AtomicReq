"""Canonicalize split candidates into reviewable atomic requirements.

This stage is deliberately read-only.  It consumes the split children plus the
document hierarchy index, then:

1. rejects non-requirements (background, quotes, field lists, marketing text);
2. expands UI labels into an observable behavior;
3. fills module / terminal / role from the document path and text;
4. adds explicit conditions, a conservative estimate and generated acceptance;
5. merges exact and near-duplicate candidates into canonical atoms;
6. writes a review catalog with provenance counts.

No database writes, no automatic import.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from app.extract.canonical_atom import (
    Atom,
    _base_atom,
)
from app.extract.canonical_behavior import (
    behavior_of,
)
from app.extract.canonical_lexicon import (
    clean_text,
)
from app.extract.canonical_report import (
    _is_ready,
    _reject_reason,
    _write_outputs,
)
from app.extract.canonical_similarity import (
    merge_groups,
)
from app.extract.canonical_split import (
    Clause,
    split_clauses,
)


def canonicalize(
    children_path: Path,
    context_path: Path,
    out_dir: Path,
    *,
    limit: int | None = None,
) -> dict[str, Any]:
    with context_path.open(encoding="utf-8") as handle:
        context = {item["candidate_id"]: item for item in map(json.loads, handle)}
    groups, rejected, total_children, total_clauses = _collect_atoms(children_path, context, limit)

    merged: list[Atom] = []
    by_domain: dict[str, list[Atom]] = defaultdict(list)
    for atom in groups.values():
        by_domain[atom.domain].append(atom)
    for atoms in by_domain.values():
        merged.extend(merge_groups(atoms))

    for atom in merged:
        digest = hashlib.sha1(atom.canonical_key.encode("utf-8")).hexdigest()[:12]
        atom.cluster_id = f"cl_{digest}"

    merged.sort(key=lambda atom: (atom.domain, atom.module, atom.statement))
    ready = [atom for atom in merged if _is_ready(atom)]
    ready_ids = {id(atom) for atom in ready}
    needs_review = [atom for atom in merged if id(atom) not in ready_ids]
    _write_outputs(out_dir, merged, ready_ids, rejected)
    manifest = {
        "children": total_children,
        "clauses": total_clauses,
        "exact_groups": len(groups),
        "canonical_atoms": len(merged),
        "ready_for_review": len(ready),
        "needs_review": len(needs_review),
        "rejected_clauses": dict(rejected),
        "rejected_total": sum(rejected.values()),
        "database_writes": 0,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def _collect_atoms(
    children_path: Path, context: dict[str, dict[str, Any]], limit: int | None
) -> tuple[dict[str, Atom], Counter[str], int, int]:
    groups: dict[str, Atom] = {}
    rejected: Counter[str] = Counter()
    total_children = total_clauses = 0
    with children_path.open(encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            if limit and total_children >= limit:
                break
            if row.get("子类型") != "原子需求":
                continue
            total_children += 1
            if total_children % 25000 == 0:
                print(
                    json.dumps(
                        {
                            "children": total_children,
                            "clauses": total_clauses,
                            "groups": len(groups),
                            "rejected": sum(rejected.values()),
                        },
                        ensure_ascii=False,
                    ),
                    file=sys.stderr,
                    flush=True,
                )
            total_clauses += _collect_row(row, context, groups, rejected)
    return groups, rejected, total_children, total_clauses


def _collect_row(
    row: dict[str, str],
    context: dict[str, dict[str, Any]],
    groups: dict[str, Atom],
    rejected: Counter[str],
) -> int:
    ctx = context.get(row.get("父ID", ""))
    if not ctx:
        rejected["missing_context"] += 1
        return 0
    text = clean_text(row.get("子内容", ""))
    if len(text) < 4:
        rejected["too_short"] += 1
        return 0
    reason = _reject_reason(text, ctx)
    if reason:
        rejected[reason] += 1
        return 0
    clauses = split_clauses(text)
    for clause in clauses:
        behavior, note = behavior_of(clause)
        if not behavior:
            rejected[note or "no_behavior"] += 1
            continue
        atom = _base_atom(behavior, clause, row, ctx)
        if atom is None:
            rejected["classifier_non_requirement"] += 1
            continue
        _add_atom(groups, atom, clause, row)
    return len(clauses)


def _add_atom(groups: dict[str, Atom], atom: Atom, clause: Clause, row: dict[str, str]) -> None:
    key = atom.signature()
    atom.canonical_key = key
    existing = groups.get(key)
    if existing:
        existing.evidence_count += 1
        existing.sources[row.get("来源文件", "")] += 1
        if len(existing.child_ids) < 20:
            existing.child_ids.append(row.get("子ID", ""))
        existing.variants.extend(clause.variants)
        if atom.quality > existing.quality:
            atom.evidence_count = existing.evidence_count
            atom.sources = existing.sources
            atom.child_ids = existing.child_ids
            atom.variants = list(dict.fromkeys(existing.variants))
            groups[key] = atom
        return
    atom.sources[row.get("来源文件", "")] += 1
    atom.child_ids.append(row.get("子ID", ""))
    groups[key] = atom


def main() -> None:
    parser = argparse.ArgumentParser(description="Canonicalize split atomic candidates")
    parser.add_argument("--children", default="var/extract/full/split_children.csv")
    parser.add_argument("--context", default="var/extract/full/context.jsonl")
    parser.add_argument("--out", default="var/extract/full/canonical")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    manifest = canonicalize(
        Path(args.children), Path(args.context), Path(args.out), limit=args.limit
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
