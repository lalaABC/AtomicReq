"""Reconstruct document hierarchy for extracted candidates.

The first extraction pass kept locators but often lost the parent section:
PDF mind maps became ``块 254`` and spreadsheet rows lost merged cells.  This
module rebuilds a structural path for each parent candidate:

- PDF mind maps: connector drawings are used to recover parent/child edges
  from block bounding boxes.
- PDF documents: the PDF outline is used as a fallback.
- XLSX/XLS: empty hierarchy cells are forward-filled within a sheet.
- DOCX: heading styles and table rows are used.
- XMind: the existing topic path is reused.

The output is a read-only JSONL index keyed by candidate id.  No database
access happens here.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.extract.context_docx import _docx_contexts
from app.extract.context_pdf import (
    _pdf_contexts,
)
from app.extract.context_spreadsheet import _spreadsheet_contexts
from app.extract.context_text import (
    Context,
)
from app.extract.context_xmind import _fallback_context, _xmind_contexts

# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------


def _record_min(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "candidate_id": record["candidate_id"],
        "source_file": record["source_file"],
        "source_title": record.get("source_title") or "",
        "source_type": record.get("source_type") or "",
        "node_path": record.get("node_path") or "",
        "locator": record.get("locator") or {},
        "statement": record.get("statement") or "",
    }


def build_context(
    requirements_path: Path,
    root: Path,
    out_path: Path,
    *,
    limit_files: int | None = None,
) -> dict[str, Any]:
    by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    total = 0
    with requirements_path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            by_source[record["source_file"]].append(_record_min(record))
            total += 1
            if limit_files and len(by_source) >= limit_files:
                break

    out_path.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = defaultdict(int)
    failures: list[dict[str, str]] = []
    written = 0
    with out_path.open("w", encoding="utf-8") as out:
        for index, (source_file, records) in enumerate(by_source.items(), start=1):
            source_type = records[0].get("source_type") or ""
            try:
                contexts = _build_file_context(
                    root / source_file, source_file, source_type, records
                )
            except Exception as exc:  # keep the index running on one bad file
                failures.append({"source_file": source_file, "error": str(exc)[:300]})
                contexts = {
                    record["candidate_id"]: _fallback_context(source_file, record)
                    for record in records
                }
            for record in records:
                context = contexts.get(record["candidate_id"]) or _fallback_context(
                    source_file, record
                )
                out.write(json.dumps(context.row(), ensure_ascii=False) + "\n")
                written += 1
                counts[context.source] += 1
            if index % 200 == 0:
                progress = {"files": index, "written": written, "last": source_file}
                print(json.dumps(progress, ensure_ascii=False), file=sys.stderr, flush=True)

    manifest = {
        "requirements": total,
        "files": len(by_source),
        "contexts": written,
        "by_source": dict(counts),
        "failures": failures[:100],
        "failure_count": len(failures),
    }
    (out_path.parent / "context_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def _build_file_context(
    full_path: Path, source_file: str, source_type: str, records: list[dict[str, Any]]
) -> dict[str, Context]:
    fallback = {
        record["candidate_id"]: _fallback_context(source_file, record) for record in records
    }
    if not full_path.exists():
        return fallback
    builders = {
        "pdf": lambda: _pdf_contexts(source_file, full_path, records),
        "xlsx": lambda: _spreadsheet_contexts(source_file, records),
        "xls": lambda: _spreadsheet_contexts(source_file, records),
        "docx": lambda: _docx_contexts(source_file, full_path, records),
        "xmind": lambda: _xmind_contexts(source_file, records),
    }
    return builders.get(source_type, lambda: fallback)()


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild document hierarchy for candidates")
    parser.add_argument("--requirements", default="var/extract/full/requirements.jsonl")
    parser.add_argument("--root", default=settings.CORPUS_ROOT)
    parser.add_argument("--out", default="var/extract/full/context.jsonl")
    parser.add_argument("--limit-files", type=int, default=None)
    args = parser.parse_args()
    manifest = build_context(
        Path(args.requirements), Path(args.root), Path(args.out), limit_files=args.limit_files
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
