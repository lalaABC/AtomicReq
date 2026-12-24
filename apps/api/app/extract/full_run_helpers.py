from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.extract.candidates import build_candidates
from app.extract.classify_patterns import normalize_text
from app.extract.parsers_extra import parse_any
from app.extract.splitter import split_candidate
from app.ingest.census import file_sha256
from app.ingest.parsers import detect_doc_type

SUPPORTED_TYPES = {
    "xmind",
    "pdf",
    "docx",
    "xlsx",
    "xls",
    "doc",
    "text",
    "markdown",
    "html",
}
KEEP_KINDS = {"atom", "business_process", "business_rule"}


def _json_line(handle, payload: dict[str, Any]) -> None:
    handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _prepare(path: Path, root: Path, state: dict[str, Any]) -> tuple[str, str, str] | None:
    relative = str(path.relative_to(root))
    if not path.is_file() or path.name == ".DS_Store":
        return None
    if any(part.startswith(".") for part in Path(relative).parts):
        return None
    if relative in state["processed_paths"]:
        return None
    state["files_seen"] += 1
    ext = path.suffix.lower() or "(none)"
    state["extensions"][ext] += 1
    doc_type = detect_doc_type(path)
    if doc_type not in SUPPORTED_TYPES or doc_type not in state["types"]:
        state["files_skipped"] += 1
        _json_line(
            state["discarded_handle"],
            {"path": relative, "status": "unsupported", "extension": ext, "doc_type": doc_type},
        )
        return None
    size_mb = path.stat().st_size / (1024 * 1024)
    if size_mb > state["max_file_mb"]:
        state["files_skipped"] += 1
        _json_line(
            state["discarded_handle"],
            {"path": relative, "status": "too_large", "size_mb": round(size_mb, 1)},
        )
        return None
    try:
        digest = file_sha256(path)
    except OSError as exc:
        state["files_skipped"] += 1
        _json_line(
            state["discarded_handle"],
            {"path": relative, "status": "hash_error", "error": str(exc)},
        )
        return None
    if digest in state["seen_hashes"]:
        state["files_skipped"] += 1
        _json_line(
            state["discarded_handle"],
            {"path": relative, "status": "duplicate_file", "sha256": digest},
        )
        return None
    state["seen_hashes"].add(digest)
    return relative, doc_type, digest


def _write_failed(
    state: dict[str, Any], relative: str, digest: str, doc_type: str, error: str
) -> None:
    state["files_skipped"] += 1
    _json_line(
        state["processed_handle"],
        {
            "path": relative,
            "sha256": digest,
            "doc_type": doc_type,
            "status": "failed",
            "error": error,
            "kept": 0,
            "review": 0,
            "discarded": 0,
            "split_children": 0,
        },
    )
    state["processed_handle"].flush()


def _write_candidates(
    parsed: Any, relative: str, digest: str, state: dict[str, Any]
) -> tuple[int, int, int, int, Counter]:
    candidates = build_candidates(
        result=parsed,
        source_file=relative,
        source_type=parsed.doc_type,
        source_sha256=digest,
    )[: state["max_candidates_per_file"]]
    kept = review = discarded = children = 0
    file_kinds: Counter = Counter()
    for candidate in candidates:
        kind = candidate.content_kind
        file_kinds[kind] += 1
        state["by_kind"][kind] += 1
        key = f"{normalize_text(candidate.statement)}|{candidate.module_path}"
        if kind in KEEP_KINDS:
            if key in state["kept_seen"]:
                discarded += 1
                continue
            state["kept_seen"].add(key)
            _json_line(state["requirements_handle"], candidate.to_dict())
            kept += 1
            state["kept_total"] += 1
            for child in split_candidate(candidate):
                _json_line(state["split_handle"], child)
                children += 1
                state["children_total"] += 1
        elif kind == "unclear":
            if key in state["review_seen"]:
                discarded += 1
                continue
            state["review_seen"].add(key)
            _json_line(state["review_handle"], candidate.to_dict())
            review += 1
            state["review_total"] += 1
        else:
            discarded += 1
    return kept, review, discarded, children, file_kinds


def process_path(path: Path, root: Path, state: dict[str, Any]) -> None:
    prepared = _prepare(path, root, state)
    if prepared is None:
        return
    relative, doc_type, digest = prepared
    state["current"] = relative
    try:
        parsed = parse_any(path)
    except Exception as exc:  # keep a batch running on one bad file
        _write_failed(state, relative, digest, doc_type, str(exc))
        return
    if parsed.status != "parsed" or not parsed.fragments:
        _write_failed(state, relative, digest, doc_type, parsed.error or "no fragments")
        return
    kept, review, discarded, children, file_kinds = _write_candidates(
        parsed, relative, digest, state
    )
    for handle in (state["requirements_handle"], state["review_handle"], state["split_handle"]):
        handle.flush()
    state["by_type"][parsed.doc_type] += 1
    state["files_processed"] += 1
    _json_line(
        state["processed_handle"],
        {
            "path": relative,
            "sha256": digest,
            "doc_type": parsed.doc_type,
            "status": "parsed",
            "fragments": len(parsed.fragments),
            "candidates": kept + review + discarded,
            "kept": kept,
            "review": review,
            "discarded": discarded,
            "split_children": children,
            "by_kind": dict(file_kinds),
        },
    )
    state["processed_handle"].flush()


def _load_jsonl_if_exists(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _counts_from_rows(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = Counter()
    for row in rows:
        counts["kept"] += int(row.get("kept", 0))
        counts["review"] += int(row.get("review", 0))
        counts["split_children"] += int(row.get("split_children", 0))
    return dict(counts)


def open_state(
    requirements_path: Path,
    review_path: Path,
    split_path: Path,
    processed_path: Path,
    discarded_path: Path,
    processed: list[dict[str, Any]],
    types: set[str],
    max_file_mb: int,
    max_candidates_per_file: int,
    *,
    resume: bool,
) -> dict[str, Any]:
    kept_rows = _load_jsonl_if_exists(requirements_path) if resume else []
    review_rows = _load_jsonl_if_exists(review_path) if resume else []
    counts = _counts_from_rows(processed)
    return {
        "types": types,
        "max_file_mb": max_file_mb,
        "max_candidates_per_file": max_candidates_per_file,
        "processed_paths": {row["path"] for row in processed if row.get("path")},
        "seen_hashes": {row["sha256"] for row in processed if row.get("sha256")},
        "kept_seen": {
            f"{normalize_text(row.get('statement', ''))}|{row.get('module_path', '')}"
            for row in kept_rows
        },
        "review_seen": {
            f"{normalize_text(row.get('statement', ''))}|{row.get('module_path', '')}"
            for row in review_rows
        },
        "by_kind": Counter(),
        "by_type": Counter(),
        "extensions": Counter(),
        "requirements_handle": requirements_path.open("a", encoding="utf-8"),
        "review_handle": review_path.open("a", encoding="utf-8"),
        "split_handle": split_path.open("a", encoding="utf-8"),
        "processed_handle": processed_path.open("a", encoding="utf-8"),
        "discarded_handle": discarded_path.open("a", encoding="utf-8"),
        "files_seen": 0,
        "files_processed": 0,
        "files_skipped": 0,
        "kept_total": counts.get("kept", 0),
        "review_total": counts.get("review", 0),
        "children_total": counts.get("split_children", 0),
        "current": "",
    }
