"""Split full extraction outputs into reviewable CSV batches. No database access."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.extract.full_run import _iter_jsonl
from app.extract.models import Candidate
from app.extract.splitter import SPLIT_HEADERS, split_row
from app.extract.writer import CSV_HEADERS, candidate_row


class BatchWriter:
    def __init__(self, directory: Path, prefix: str, headers: list[str], size: int):
        self.directory = directory
        self.prefix = prefix
        self.headers = headers
        self.size = size
        self.part = 0
        self.rows = 0
        self.handle = None
        self.writer = None
        self.files: list[dict[str, Any]] = []
        self.total = 0

    def _open(self) -> None:
        self.part += 1
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{self.prefix}_{self.part:03d}.csv"
        self.handle = path.open("w", encoding="utf-8-sig", newline="")
        self.writer = csv.DictWriter(self.handle, fieldnames=self.headers, quoting=csv.QUOTE_ALL)
        self.writer.writeheader()
        self.files.append({"path": str(path), "rows": 0})
        self.rows = 0

    def write(self, row: dict[str, Any]) -> None:
        if self.handle is None or self.rows >= self.size:
            self.close()
            self._open()
        writer = self.writer
        if writer is None:
            raise RuntimeError("批次写入器尚未打开")
        writer.writerow(row)
        self.rows += 1
        self.total += 1
        self.files[-1]["rows"] += 1

    def close(self) -> None:
        if self.handle is not None:
            self.handle.close()
            self.handle = None
            self.writer = None


def make_batches(out_dir: Path, *, batch_size: int = 50000) -> dict[str, Any]:
    base = out_dir / "batches"
    requirements_dir = base / "requirements"
    split_dir = base / "split_children"
    review_dir = base / "review"
    requirements_dir.mkdir(parents=True, exist_ok=True)
    split_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)

    # Requirements by business domain.
    domain_counts: Counter = Counter()
    domain_batches: dict[str, BatchWriter] = {}
    for row in _iter_jsonl(out_dir / "requirements.jsonl"):
        candidate = Candidate(**row)
        domain = candidate.business_domain or "other"
        domain_counts[domain] += 1
        writer = domain_batches.get(domain)
        if writer is None:
            writer = BatchWriter(requirements_dir, domain, CSV_HEADERS, batch_size)
            domain_batches[domain] = writer
        writer.write(candidate_row(candidate))
    for writer in domain_batches.values():
        writer.close()

    # Split children by child kind.
    split_counts: Counter = Counter()
    split_batches: dict[str, BatchWriter] = {}
    for row in _iter_jsonl(out_dir / "split_children.jsonl"):
        kind = row.get("child_kind") or "unknown"
        split_counts[kind] += 1
        writer = split_batches.get(kind)
        if writer is None:
            writer = BatchWriter(split_dir, kind, SPLIT_HEADERS, batch_size)
            split_batches[kind] = writer
        writer.write(split_row(row))
    for writer in split_batches.values():
        writer.close()

    # Review queue in fixed-size batches.
    review_writer = BatchWriter(review_dir, "review", CSV_HEADERS, batch_size)
    review_count = 0
    for row in _iter_jsonl(out_dir / "review.jsonl"):
        review_writer.write(candidate_row(Candidate(**row)))
        review_count += 1
    review_writer.close()

    index = {
        "batch_size": batch_size,
        "requirements": {
            "total": sum(domain_counts.values()),
            "by_domain": dict(domain_counts),
            "files": {domain: writer.files for domain, writer in sorted(domain_batches.items())},
        },
        "split_children": {
            "total": sum(split_counts.values()),
            "by_kind": dict(split_counts),
            "files": {kind: writer.files for kind, writer in sorted(split_batches.items())},
        },
        "review": {"total": review_count, "files": review_writer.files},
    }
    (base / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (base / "README.md").write_text(
        "# 全量抽取分批\n\n"
        "- `requirements/<domain>_001.csv`：按业务域分批，每批最多 "
        f"{batch_size:,} 行。\n"
        "- `split_children/<kind>_001.csv`：按子类型分批（原子/规则/流程步骤）。\n"
        "- `review/review_001.csv`：待判断候选。\n"
        "- `index.json`：每批行数与文件清单。\n\n"
        "建议先处理原子需求批次，再处理规则和流程步骤。\n",
        encoding="utf-8",
    )
    return index


def main() -> None:
    parser = argparse.ArgumentParser(description="Create review batches from full extraction")
    parser.add_argument("--out", default="var/extract/full")
    parser.add_argument("--batch-size", type=int, default=50000)
    args = parser.parse_args()
    print(
        json.dumps(
            make_batches(Path(args.out), batch_size=args.batch_size),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
