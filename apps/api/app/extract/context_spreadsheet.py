"""Spreadsheet (XLSX/XLS) hierarchy rebuild."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.extract.context_text import (
    _HEADER_ROW,
    _SENTENCE_MARK,
    Context,
    _context_from_path,
    _terminal,
)


def _spreadsheet_contexts(source_file: str, records: list[dict[str, Any]]) -> dict[str, Context]:
    by_sheet: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        locator = record.get("locator") or {}
        by_sheet[str(locator.get("sheet") or "")].append(record)

    result: dict[str, Context] = {}
    for sheet, sheet_records in by_sheet.items():
        sheet_records.sort(key=lambda record: int((record.get("locator") or {}).get("row") or 0))
        last: list[str] = []
        for record in sheet_records:
            raw_cells = (record.get("locator") or {}).get("cells") or []
            cells = [str(value or "").strip() for value in raw_cells]
            filled: list[str] = []
            for index, value in enumerate(cells):
                if value:
                    if index < len(last):
                        last[index] = value
                    else:
                        last.extend([""] * (index - len(last) + 1))
                        last[index] = value
                filled.append(last[index] if index < len(last) else "")
            header_like = bool(_HEADER_ROW.search(" ".join(filled))) and not _SENTENCE_MARK.search(
                " ".join(filled)
            )
            if header_like:
                # Header names are column labels, not a hierarchy for later rows.
                for index, value in enumerate(cells):
                    if value and index < len(last):
                        last[index] = ""
                result[record["candidate_id"]] = _context_from_path(
                    record["candidate_id"],
                    source_file,
                    [sheet, record.get("source_title") or ""],
                    "xlsx_header",
                    0.4,
                )
                continue
            structural = [
                value
                for value in filled[:-1]
                if value
                and len(value) <= 48
                and not _SENTENCE_MARK.search(value)
                and not _terminal(value)
            ]
            tail = record.get("statement") or (cells[-1] if cells else "")
            result[record["candidate_id"]] = _context_from_path(
                record["candidate_id"],
                source_file,
                [sheet, *structural, tail],
                "xlsx_columns",
                0.88,
            )
    return result
