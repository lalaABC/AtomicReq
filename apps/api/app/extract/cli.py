"""Offline extraction CLI: scan corpus -> parse -> classify -> CSV/JSONL. No DB writes.

Example:
    uv run python -m app.extract.cli \
      --root <语料根，默认读配置 CORPUS_ROOT> \
      --out var/extract/phase1-sample \
      --limit-files 30
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import settings
from app.extract.cli_helpers import SUPPORTED_TYPES, process_file
from app.extract.writer import (
    distribution,
    simple_distribution,
    write_candidates_csv,
    write_candidates_jsonl,
    write_duplicates_csv,
    write_manifest,
    write_quotes_csv,
    write_simple_review,
    write_subset_csv,
)

DEFAULT_TYPES = "xmind,pdf,docx,xlsx,xls,doc,text,markdown,html"


def extract(
    root: Path,
    out_dir: Path,
    *,
    limit_files: int = 30,
    types: set[str] | None = None,
    max_candidates: int = 5000,
    dedupe: bool = True,
) -> dict:
    types = types or SUPPORTED_TYPES
    out_dir.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now(UTC)
    summary = {
        "root": str(root),
        "out_dir": str(out_dir),
        "files_seen": 0,
        "files_parsed": 0,
        "files_skipped_duplicate": 0,
        "files_unsupported": 0,
        "files_failed": 0,
        "candidates": 0,
        "duplicates": 0,
        "quotes": 0,
        "errors": [],
    }
    files: list[dict] = []
    candidates = []
    duplicates = []
    quotes = []
    seen_files: dict[str, str] = {}
    seen_text: dict[str, str] = {}
    by_type: Counter[str] = Counter()

    state = {
        "summary": summary,
        "files": files,
        "candidates": candidates,
        "duplicates": duplicates,
        "quotes": quotes,
        "seen_files": seen_files,
        "seen_text": seen_text,
        "by_type": by_type,
        "max_candidates": max_candidates,
    }
    for path in sorted(root.rglob("*")):
        if summary["files_parsed"] >= limit_files or len(candidates) >= max_candidates:
            break
        process_file(path, root, types, dedupe, state)

    write_candidates_csv(candidates, out_dir / "candidates.csv")
    write_candidates_jsonl(candidates, out_dir / "candidates.jsonl")
    write_duplicates_csv(duplicates, out_dir / "duplicates.csv")
    write_quotes_csv(quotes, out_dir / "quotes.csv")
    write_subset_csv(
        candidates,
        out_dir / "rejected.csv",
        lambda candidate: candidate.content_kind == "non_requirement",
    )
    write_subset_csv(
        candidates,
        out_dir / "review.csv",
        lambda candidate: candidate.needs_review or candidate.content_kind == "unclear",
    )
    write_simple_review(candidates, out_dir)

    finished_at = datetime.now(UTC)
    manifest = {
        "schema": "atomicreq.extraction.v1",
        "root": str(root),
        "out_dir": str(out_dir),
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "duration_seconds": round((finished_at - started_at).total_seconds(), 2),
        "config": {
            "limit_files": limit_files,
            "types": sorted(types),
            "max_candidates": max_candidates,
            "dedupe": dedupe,
        },
        "summary": {
            **summary,
            "candidates": len(candidates),
            "duplicates": len(duplicates),
            "quotes": len(quotes),
            "by_source_type": dict(by_type),
            **distribution(candidates),
            "simple_groups": simple_distribution(candidates),
        },
        "files": files,
    }
    write_manifest(manifest, out_dir / "manifest.json")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline corpus extraction and classification")
    parser.add_argument("--root", default=settings.CORPUS_ROOT)
    parser.add_argument("--out", default="var/extract/phase1-sample")
    parser.add_argument("--limit-files", type=int, default=30)
    parser.add_argument("--types", default=DEFAULT_TYPES)
    parser.add_argument("--max-candidates", type=int, default=5000)
    parser.add_argument("--no-dedupe", action="store_true")
    args = parser.parse_args()

    types = {name.strip().lower() for name in args.types.split(",") if name.strip()}
    unknown = types - SUPPORTED_TYPES
    if unknown:
        raise SystemExit(f"Unsupported types: {sorted(unknown)}")

    manifest = extract(
        Path(args.root).expanduser(),
        Path(args.out),
        limit_files=args.limit_files,
        types=types,
        max_candidates=args.max_candidates,
        dedupe=not args.no_dedupe,
    )
    print(json.dumps(manifest["summary"], ensure_ascii=False, indent=2))
    print(f"\nOutput written to {args.out}")


if __name__ == "__main__":
    main()
