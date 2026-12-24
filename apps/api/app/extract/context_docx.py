"""DOCX hierarchy rebuild from heading styles and table rows."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from app.extract.context_text import (
    _HEADING_PATTERN,
    _SENTENCE_MARK,
    Context,
    _context_from_path,
    _meaningful_path,
)


def _docx_headings(document: Any) -> tuple[dict[int, list[str]], dict[int, list[str]]]:
    paragraph_paths: dict[int, list[str]] = {}
    table_paths: dict[int, list[str]] = {}
    stack: list[tuple[int, str]] = []
    table_index = 0
    body = document.element.body
    paragraph_index = 0
    for child in body.iterchildren():
        tag = str(child.tag)
        if tag.endswith("}p"):
            try:
                paragraph = document.paragraphs[paragraph_index]
            except IndexError:
                paragraph_index += 1
                continue
            text = paragraph.text.strip()
            style = paragraph.style.name if paragraph.style else ""
            match = _HEADING_PATTERN.match(style)
            if match:
                level = int(match.group(1))
                stack = [item for item in stack if item[0] < level]
                stack.append((level, text))
                path = [item[1] for item in stack]
            else:
                path = [item[1] for item in stack]
            if text:
                paragraph_paths[paragraph_index] = _meaningful_path(path)
            paragraph_index += 1
        elif tag.endswith("}tbl"):
            table_paths[table_index] = _meaningful_path([item[1] for item in stack])
            table_index += 1
    return paragraph_paths, table_paths


def _docx_contexts(
    source_file: str, full_path: Path, records: list[dict[str, Any]]
) -> dict[str, Context]:
    import docx

    document = docx.Document(str(full_path))
    paragraph_paths, table_paths = _docx_headings(document)
    result: dict[str, Context] = {}
    table_last: dict[int, list[str]] = defaultdict(list)
    for record in records:
        locator = record.get("locator") or {}
        path: list[str] = []
        source = "docx_fallback"
        confidence = 0.4
        if locator.get("paragraph") is not None:
            path = [
                *paragraph_paths.get(int(locator["paragraph"]), []),
                str(record.get("statement") or ""),
            ]
            source = "docx_headings"
            confidence = 0.9
        elif locator.get("table") is not None:
            table_index = int(locator["table"])
            cells = [str(value or "").strip() for value in locator.get("cells") or []]
            last = table_last[table_index]
            filled: list[str] = []
            for index, value in enumerate(cells):
                if value:
                    if index < len(last):
                        last[index] = value
                    else:
                        last.extend([""] * (index - len(last) + 1))
                        last[index] = value
                filled.append(last[index] if index < len(last) else "")
            structural = [
                value
                for value in filled[:-1]
                if value and len(value) <= 48 and not _SENTENCE_MARK.search(value)
            ]
            path = [
                *table_paths.get(table_index, []),
                *structural,
                str(record.get("statement") or ""),
            ]
            source = "docx_table"
            confidence = 0.75
        if not path:
            path = [record.get("source_title") or ""]
        result[record["candidate_id"]] = _context_from_path(
            record["candidate_id"], source_file, path, source, confidence
        )
    return result
