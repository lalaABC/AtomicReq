"""Extra parsers for legacy Office formats, kept outside the DB-ingest parser."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from app.ingest.parsers import ParsedFragment, ParseResult, detect_doc_type, parse_file


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def parse_xls(path: Path) -> ParseResult:
    try:
        import xlrd
    except ImportError:
        return ParseResult(doc_type="xls", status="unsupported", error="xlrd is not installed")
    try:
        workbook = xlrd.open_workbook(str(path))
    except Exception as exc:
        return ParseResult(doc_type="xls", status="failed", error=str(exc))

    fragments: list[ParsedFragment] = []
    for sheet in workbook.sheets():
        header: list[str] = []
        for row_index in range(min(sheet.nrows, 2000)):
            values = [_cell_text(sheet.cell_value(row_index, col)) for col in range(sheet.ncols)]
            if not any(values):
                continue
            if not header:
                header = values
                continue
            text = " | ".join(value for value in values if value)
            if not text:
                continue
            fragments.append(
                ParsedFragment(
                    locator_type="xls_row",
                    locator={
                        "sheet": sheet.name,
                        "row": row_index + 1,
                        "cells": values,
                        "header": header,
                    },
                    node_path=f"{sheet.name} 第 {row_index + 1} 行",
                    text=text,
                    confidence=0.85,
                )
            )
    return ParseResult(
        doc_type="xls",
        fragments=fragments,
        meta={"sheets": [sheet.name for sheet in workbook.sheets()]},
    )


def parse_legacy_doc(path: Path) -> ParseResult:
    try:
        result = subprocess.run(
            ["textutil", "-convert", "txt", "-stdout", str(path)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return ParseResult(doc_type="doc", status="failed", error=str(exc))
    if result.returncode != 0:
        return ParseResult(
            doc_type="doc",
            status="failed",
            error=(result.stderr or "textutil conversion failed").strip()[:300],
        )
    fragments: list[ParsedFragment] = []
    for index, line in enumerate(result.stdout.splitlines(), start=1):
        text = line.strip()
        if len(text) < 2:
            continue
        fragments.append(
            ParsedFragment(
                locator_type="doc_line",
                locator={"line": index},
                node_path=f"第 {index} 行",
                text=text,
                confidence=0.7,
            )
        )
    return ParseResult(
        doc_type="doc",
        fragments=fragments,
        meta={"lines": len(result.stdout.splitlines()), "converted_by": "textutil"},
    )


def parse_any(path: Path) -> ParseResult:
    doc_type = detect_doc_type(path)
    if doc_type == "xls":
        return parse_xls(path)
    if doc_type == "doc":
        return parse_legacy_doc(path)
    return parse_file(path)
