from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from app.core.config import settings
from app.ingest.parsers import detect_doc_type

PARSEABLE = {"xmind", "pdf", "docx", "xlsx", "text", "markdown", "html"}


@dataclass
class CensusRow:
    path: str
    ext: str
    size: int
    sha256: str
    doc_type: str
    parseable: bool
    duplicate: bool


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def census(root: Path, out: Path, *, max_files: int | None = None) -> dict:
    rows: list[CensusRow] = []
    seen: dict[str, str] = {}
    by_ext: Counter[str] = Counter()
    duplicates = 0
    errors = 0

    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name == ".DS_Store":
            continue
        if any(part.startswith(".") for part in path.relative_to(root).parts):
            continue
        if max_files is not None and len(rows) >= max_files:
            break
        try:
            size = path.stat().st_size
            digest = file_sha256(path)
        except OSError:
            errors += 1
            continue
        ext = path.suffix.lower() or "(none)"
        doc_type = detect_doc_type(path)
        duplicate = digest in seen
        if duplicate:
            duplicates += 1
        else:
            seen[digest] = str(path)
        by_ext[ext] += 1
        rows.append(
            CensusRow(
                path=str(path),
                ext=ext,
                size=size,
                sha256=digest,
                doc_type=doc_type,
                parseable=doc_type in PARSEABLE,
                duplicate=duplicate,
            )
        )

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(asdict(row), ensure_ascii=False) + "\n")

    summary = {
        "root": str(root),
        "files": len(rows),
        "duplicates": duplicates,
        "errors": errors,
        "total_bytes": sum(row.size for row in rows),
        "parseable": sum(1 for row in rows if row.parseable),
        "by_ext": dict(by_ext.most_common()),
    }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only corpus census")
    parser.add_argument("--root", default=settings.CORPUS_ROOT)
    parser.add_argument("--out", default="var/census.jsonl")
    parser.add_argument("--max-files", type=int, default=None)
    args = parser.parse_args()

    summary = census(Path(args.root).expanduser(), Path(args.out), max_files=args.max_files)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nJSONL written to {args.out}")


if __name__ == "__main__":
    main()
