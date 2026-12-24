"""Full-corpus extraction run with checkpoint/resume and streaming outputs.

This script never imports the database. It writes:
  requirements.jsonl/.csv   kept atom/process/rule candidates
  split_children.jsonl/.csv every candidate split into atoms/rules/steps
  review.jsonl/.csv          unclear candidates for later review
  discarded_counts.jsonl     per-file discarded counts (no row explosion)
  processed.jsonl            checkpoint: one line per handled file
  progress.json              current counters
  manifest.json              final summary

Run:
  python -m app.extract.full_run --root <语料根，默认读配置 CORPUS_ROOT> \
    --out var/extract/full --resume
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.extract.full_run_helpers import SUPPORTED_TYPES, open_state, process_path
from app.extract.models import Candidate
from app.extract.splitter import SPLIT_HEADERS, split_candidate, split_row
from app.extract.writer import CSV_HEADERS, candidate_row


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _acquire_lock(out_dir: Path) -> Path:
    lock_path = out_dir / ".full_run.lock"
    if lock_path.exists():
        try:
            pid = int(lock_path.read_text(encoding="utf-8").strip())
        except (ValueError, OSError):
            pid = 0
        if pid and _pid_alive(pid):
            raise SystemExit(
                f"Another full extraction is already running (pid {pid}). "
                f"Stop it first or remove {lock_path}."
            )
    lock_path.write_text(str(os.getpid()), encoding="utf-8")
    return lock_path


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _append_csv_row(handle, headers: list[str], row: dict[str, Any]) -> None:
    if handle.tell() == 0:
        writer = csv.DictWriter(handle, fieldnames=headers, quoting=csv.QUOTE_ALL)
        writer.writeheader()
    else:
        writer = csv.DictWriter(handle, fieldnames=headers, quoting=csv.QUOTE_ALL)
    writer.writerow(row)


def _progress(
    out_dir: Path,
    *,
    started_at: datetime,
    files_seen: int,
    files_processed: int,
    files_skipped: int,
    kept: int,
    review: int,
    children: int,
    current: str,
    by_kind: Counter,
    by_type: Counter,
    extensions: Counter,
) -> dict[str, Any]:
    elapsed = max(0.001, (datetime.now(UTC) - started_at).total_seconds())
    payload = {
        "updated_at": datetime.now(UTC).isoformat(),
        "elapsed_seconds": round(elapsed, 1),
        "files_seen": files_seen,
        "files_processed": files_processed,
        "files_skipped": files_skipped,
        "kept": kept,
        "review": review,
        "split_children": children,
        "files_per_minute": round(files_processed / elapsed * 60, 2) if elapsed else 0,
        "current_file": current,
        "by_kind": dict(by_kind),
        "by_source_type": dict(by_type),
        "unsupported_extensions": dict(extensions.most_common(30)),
    }
    _atomic_write_json(out_dir / "progress.json", payload)
    return payload


def run(
    root: Path,
    out_dir: Path,
    *,
    resume: bool = False,
    types: set[str] | None = None,
    limit_files: int | None = None,
    max_file_mb: int = 250,
    max_candidates_per_file: int = 5000,
    log_every: int = 25,
) -> dict[str, Any]:
    types = types or SUPPORTED_TYPES
    out_dir.mkdir(parents=True, exist_ok=True)
    lock_path = _acquire_lock(out_dir)
    started_at = datetime.now(UTC)

    processed_path = out_dir / "processed.jsonl"
    requirements_path = out_dir / "requirements.jsonl"
    review_path = out_dir / "review.jsonl"
    split_path = out_dir / "split_children.jsonl"
    discarded_path = out_dir / "discarded_counts.jsonl"

    processed = _load_jsonl(processed_path) if resume else []
    state = open_state(
        requirements_path,
        review_path,
        split_path,
        processed_path,
        discarded_path,
        processed,
        types,
        max_file_mb,
        max_candidates_per_file,
        resume=resume,
    )
    requirements_handle = state["requirements_handle"]
    review_handle = state["review_handle"]
    split_handle = state["split_handle"]
    processed_handle = state["processed_handle"]
    discarded_handle = state["discarded_handle"]
    by_kind = state["by_kind"]
    by_type = state["by_type"]
    extensions = state["extensions"]

    try:
        for path in sorted(root.rglob("*")):
            if limit_files is not None and state["files_processed"] >= limit_files:
                break
            before = state["files_processed"]
            process_path(path, root, state)
            files_processed = state["files_processed"]
            if log_every and files_processed != before and files_processed % log_every == 0:
                progress = _progress(
                    out_dir,
                    started_at=started_at,
                    files_seen=state["files_seen"],
                    files_processed=files_processed,
                    files_skipped=state["files_skipped"],
                    kept=state["kept_total"],
                    review=state["review_total"],
                    children=state["children_total"],
                    current=state["current"],
                    by_kind=by_kind,
                    by_type=by_type,
                    extensions=extensions,
                )
                print(json.dumps(progress, ensure_ascii=False), flush=True)
    finally:
        requirements_handle.close()
        review_handle.close()
        split_handle.close()
        processed_handle.close()
        discarded_handle.close()
        if lock_path.exists():
            lock_path.unlink()

    progress = _progress(
        out_dir,
        started_at=started_at,
        files_seen=state["files_seen"],
        files_processed=state["files_processed"],
        files_skipped=state["files_skipped"],
        kept=state["kept_total"],
        review=state["review_total"],
        children=state["children_total"],
        current=state["current"],
        by_kind=by_kind,
        by_type=by_type,
        extensions=extensions,
    )
    return progress


def _iter_jsonl(path: Path):
    if not path.exists():
        return
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                yield json.loads(line)


def finalize(out_dir: Path) -> dict[str, Any]:
    counts = Counter()
    by_kind = Counter()
    by_domain = Counter()
    by_rule_type = Counter()
    by_subtype = Counter()
    by_form = Counter()
    by_atomicity = Counter()

    with (out_dir / "requirements.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for row in _iter_jsonl(out_dir / "requirements.jsonl"):
            candidate = Candidate(**row)
            writer.writerow(candidate_row(candidate))
            counts["requirements"] += 1
            by_kind[candidate.content_kind] += 1
            by_domain[candidate.business_domain] += 1
            by_rule_type[candidate.rule_type] += 1 if candidate.rule_type else 0
            by_subtype[candidate.requirement_subtype] += 1
            by_form[candidate.requirement_form] += 1
            by_atomicity[candidate.atomicity] += 1

    review_count = 0
    with (out_dir / "review.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for row in _iter_jsonl(out_dir / "review.jsonl"):
            writer.writerow(candidate_row(Candidate(**row)))
            review_count += 1

    child_count = 0
    with (out_dir / "split_children.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SPLIT_HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for row in _iter_jsonl(out_dir / "split_children.jsonl"):
            writer.writerow(split_row(row))
            child_count += 1

    files_processed = 0
    files_failed = 0
    by_source_type = Counter()
    for row in _iter_jsonl(out_dir / "processed.jsonl"):
        if row.get("status") == "parsed":
            files_processed += 1
            by_source_type[row.get("doc_type") or "unknown"] += 1
        elif row.get("status") == "failed":
            files_failed += 1

    manifest = {
        "schema": "atomicreq.full-extraction.v1",
        "finished_at": datetime.now(UTC).isoformat(),
        "requirements": counts["requirements"],
        "review": review_count,
        "split_children": child_count,
        "files_processed": files_processed,
        "files_failed": files_failed,
        "by_source_type": dict(by_source_type),
        "by_kind": dict(by_kind),
        "by_domain": dict(by_domain),
        "by_rule_type": {key: value for key, value in by_rule_type.items() if key},
        "by_subtype": dict(by_subtype),
        "by_form": dict(by_form),
        "by_atomicity": dict(by_atomicity),
    }
    _atomic_write_json(out_dir / "manifest.json", manifest)
    return manifest


def resplit(out_dir: Path) -> dict[str, Any]:
    """Regenerate split_children.jsonl from requirements.jsonl without re-parsing files."""
    source = out_dir / "requirements.jsonl"
    target = out_dir / "split_children.jsonl"
    tmp = target.with_suffix(".jsonl.tmp")
    counts = Counter()
    total = 0
    with tmp.open("w", encoding="utf-8") as handle:
        for row in _iter_jsonl(source):
            candidate = Candidate(**row)
            for child in split_candidate(candidate):
                handle.write(json.dumps(child, ensure_ascii=False) + "\n")
                counts[child["child_kind"]] += 1
                total += 1
    tmp.replace(target)
    summary = {"split_children": total, "by_child_kind": dict(counts)}
    _atomic_write_json(out_dir / "resplit_summary.json", summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Full corpus extraction and splitting")
    parser.add_argument("--root", default=settings.CORPUS_ROOT)
    parser.add_argument("--out", default="var/extract/full")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--types", default=",".join(sorted(SUPPORTED_TYPES)))
    parser.add_argument("--limit-files", type=int, default=None)
    parser.add_argument("--max-file-mb", type=int, default=250)
    parser.add_argument("--max-candidates-per-file", type=int, default=5000)
    parser.add_argument("--log-every", type=int, default=25)
    parser.add_argument("--finalize", action="store_true")
    parser.add_argument("--resplit", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out)
    if args.resplit:
        print(json.dumps(resplit(out_dir), ensure_ascii=False, indent=2))
        return
    if args.finalize:
        print(json.dumps(finalize(out_dir), ensure_ascii=False, indent=2))
        return
    types = {name.strip().lower() for name in args.types.split(",") if name.strip()}
    progress = run(
        Path(args.root).expanduser(),
        out_dir,
        resume=args.resume,
        types=types,
        limit_files=args.limit_files,
        max_file_mb=args.max_file_mb,
        max_candidates_per_file=args.max_candidates_per_file,
        log_every=args.log_every,
    )
    print(json.dumps(progress, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
