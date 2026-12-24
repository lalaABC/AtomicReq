from __future__ import annotations

from pathlib import Path
from typing import Any

from app.extract.candidates import build_candidates
from app.extract.classify_patterns import normalize_text
from app.extract.parsers_extra import parse_any
from app.extract.quotes import parse_filename_quote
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


def _prepare_file(
    path: Path, root: Path, types: set[str], dedupe: bool, state: dict[str, Any]
) -> tuple[str, str, str, Any] | None:
    summary = state["summary"]
    relative = str(path.relative_to(root))
    if not path.is_file() or path.name == ".DS_Store":
        return None
    if any(part.startswith(".") for part in Path(relative).parts):
        return None
    doc_type = detect_doc_type(path)
    if doc_type not in SUPPORTED_TYPES or doc_type not in types:
        summary["files_unsupported"] += 1
        return None
    summary["files_seen"] += 1
    try:
        digest = file_sha256(path)
    except OSError as exc:
        summary["files_failed"] += 1
        summary["errors"].append({"path": str(path), "error": str(exc)})
        return None
    seen_files = state["seen_files"]
    if dedupe and digest in seen_files:
        summary["files_skipped_duplicate"] += 1
        state["files"].append(
            {
                "path": relative,
                "type": doc_type,
                "sha256": digest,
                "status": "duplicate",
                "duplicate_of": seen_files[digest],
                "candidates": 0,
            }
        )
        return None
    seen_files[digest] = relative
    try:
        parsed = parse_any(path)
    except Exception as exc:
        summary["files_failed"] += 1
        summary["errors"].append({"path": str(path), "error": str(exc)})
        return None
    if parsed.status != "parsed" or not parsed.fragments:
        summary["files_failed"] += 1
        summary["errors"].append({"path": relative, "error": parsed.error or "no fragments"})
        return None
    return relative, doc_type, digest, parsed


def process_file(
    path: Path,
    root: Path,
    types: set[str],
    dedupe: bool,
    state: dict[str, Any],
) -> None:
    summary = state["summary"]
    prepared = _prepare_file(path, root, types, dedupe, state)
    if prepared is None:
        return
    relative, doc_type, digest, parsed = prepared
    candidates = state["candidates"]
    duplicates = state["duplicates"]
    seen_text = state["seen_text"]
    kept = 0
    for candidate in build_candidates(
        result=parsed,
        source_file=relative,
        source_type=parsed.doc_type,
        source_sha256=digest,
    ):
        key = normalize_text(candidate.statement)
        if dedupe and key in seen_text:
            candidate.duplicate_of = seen_text[key]
            duplicates.append(candidate)
            summary["duplicates"] += 1
            continue
        seen_text[key] = candidate.candidate_id
        candidates.append(candidate)
        kept += 1
        if len(candidates) >= state["max_candidates"]:
            break
    quote = parse_filename_quote(path, relative)
    if quote is not None:
        state["quotes"].append(quote)
        summary["quotes"] += 1
    summary["files_parsed"] += 1
    state["by_type"][parsed.doc_type] += 1
    state["files"].append(
        {
            "path": relative,
            "type": parsed.doc_type,
            "sha256": digest,
            "status": "parsed",
            "fragments": len(parsed.fragments),
            "candidates": kept,
        }
    )
