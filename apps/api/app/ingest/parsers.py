"""Parsers that turn source files into locatable fragments.

Every fragment carries a locator that can be resolved back to the original:
- xmind: sheet + topic id + title path
- pdf: page number + page size
- docx: paragraph index or table/row
- xlsx: sheet + row
- text: line range
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ParsedFragment:
    locator_type: str
    locator: dict[str, Any]
    node_path: str | None
    text: str
    context: str | None = None
    confidence: float = 0.8

    @property
    def hash(self) -> str:
        payload = json.dumps(
            {"locator": self.locator, "text": self.text}, ensure_ascii=False, sort_keys=True
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass
class ParseResult:
    doc_type: str
    fragments: list[ParsedFragment] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    status: str = "parsed"
    error: str | None = None


PARSEABLE_TYPES = {"xmind", "pdf", "docx", "xlsx", "text", "markdown", "html"}


def detect_doc_type(path: Path) -> str:
    ext = path.suffix.lower()
    return {
        ".xmind": "xmind",
        ".pdf": "pdf",
        ".docx": "docx",
        ".doc": "doc",
        ".xlsx": "xlsx",
        ".xls": "xls",
        ".txt": "text",
        ".md": "markdown",
        ".html": "html",
        ".htm": "html",
    }.get(ext, "unknown")


def parse_file(path: Path) -> ParseResult:
    doc_type = detect_doc_type(path)
    try:
        if doc_type == "xmind":
            return parse_xmind(path)
        if doc_type == "pdf":
            return parse_pdf(path)
        if doc_type == "docx":
            return parse_docx(path)
        if doc_type == "xlsx":
            return parse_xlsx(path)
        if doc_type in {"text", "markdown"}:
            return parse_text(path, doc_type)
        if doc_type == "html":
            return parse_html(path)
        if doc_type in {"doc", "xls"}:
            return ParseResult(
                doc_type=doc_type,
                status="unsupported",
                error="Legacy binary Office format; convert with textutil/LibreOffice first",
            )
        return ParseResult(doc_type=doc_type, status="unsupported", error="Unknown type")
    except Exception as exc:  # keep the importer running on a single bad file
        return ParseResult(doc_type=doc_type, status="failed", error=str(exc))


def parse_xmind(path: Path) -> ParseResult:
    fragments: list[ParsedFragment] = []
    meta: dict[str, Any] = {}
    payload: dict[str, Any] | list[Any] | None = None

    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            meta["entries"] = names[:20]
            for candidate in ("content.json", "content.xml"):
                if candidate in names:
                    raw = archive.read(candidate)
                    if candidate.endswith(".json"):
                        payload = json.loads(raw.decode("utf-8"))
                    else:
                        payload = _parse_xmind_xml(raw.decode("utf-8", errors="ignore"))
                    break
    else:
        try:
            payload = json.loads(path.read_text("utf-8", errors="ignore"))
        except json.JSONDecodeError:
            payload = _parse_xmind_xml(path.read_text("utf-8", errors="ignore"))

    if not payload:
        return ParseResult(doc_type="xmind", status="failed", error="No content.json/xml found")

    sheets = payload if isinstance(payload, list) else payload.get("sheets", [])
    for sheet_index, sheet in enumerate(sheets):
        title = sheet.get("title") or f"Sheet{sheet_index + 1}"
        root = sheet.get("rootTopic") or sheet.get("topic") or {}
        _walk_topic(root, [title], fragments, sheet_index, title)
    meta["sheets"] = len(sheets)
    return ParseResult(doc_type="xmind", fragments=fragments, meta=meta)


def _walk_topic(
    topic: dict[str, Any],
    path: list[str],
    out: list[ParsedFragment],
    sheet_index: int,
    sheet_title: str,
) -> None:
    title = str(topic.get("title") or "").strip()
    current_path = path + ([title] if title else [])
    if title:
        notes = ""
        note_obj = topic.get("notes")
        if isinstance(note_obj, dict):
            plain = note_obj.get("plain")
            if isinstance(plain, dict):
                notes = str(plain.get("content") or "")
            elif isinstance(plain, str):
                notes = plain
        out.append(
            ParsedFragment(
                locator_type="xmind_node",
                locator={
                    "sheet_index": sheet_index,
                    "sheet": sheet_title,
                    "topic_id": topic.get("id"),
                    "path": current_path,
                },
                node_path=" / ".join(current_path),
                text=title,
                context=notes or None,
                confidence=0.85,
            )
        )
        if notes:
            out.append(
                ParsedFragment(
                    locator_type="xmind_note",
                    locator={
                        "sheet_index": sheet_index,
                        "sheet": sheet_title,
                        "topic_id": topic.get("id"),
                        "path": current_path,
                    },
                    node_path=" / ".join(current_path),
                    text=notes,
                    context=title,
                    confidence=0.8,
                )
            )

    children = topic.get("children") or {}
    attached = children.get("attached") if isinstance(children, dict) else None
    for child in attached or []:
        if isinstance(child, dict):
            _walk_topic(child, current_path, out, sheet_index, sheet_title)


def _parse_xmind_xml(text: str) -> dict[str, Any]:
    """Minimal old-XMind XML fallback: extract topic titles in document order."""
    import xml.etree.ElementTree as ET

    root = ET.fromstring(text)
    topics = []
    for node in root.iter():
        if node.tag.lower().endswith("topic"):
            title = node.attrib.get("title") or ""
            if title:
                topics.append({"title": title, "children": {"attached": []}})
    return {
        "sheets": [
            {"title": "Sheet1", "rootTopic": {"title": "root", "children": {"attached": topics}}}
        ]
    }


def parse_pdf(path: Path) -> ParseResult:
    import pymupdf

    fragments: list[ParsedFragment] = []
    with pymupdf.open(path) as document:
        meta = {
            "pages": document.page_count,
            "title": document.metadata.get("title") if document.metadata else None,
        }
        for page_index in range(document.page_count):
            page = document.load_page(page_index)
            rect = page.rect
            is_long = rect.height > 5000
            blocks = page.get_text("blocks")
            created = 0
            for block_index, block in enumerate(blocks):
                text = str(block[4]).strip() if len(block) > 4 else ""
                if not text:
                    continue
                bbox = [round(float(value), 2) for value in block[:4]]
                fragments.append(
                    ParsedFragment(
                        locator_type="pdf_block",
                        locator={
                            "page": page_index + 1,
                            "block": block_index,
                            "bbox": bbox,
                            "width": round(rect.width, 2),
                            "height": round(rect.height, 2),
                            "long_canvas": is_long,
                        },
                        node_path=f"第 {page_index + 1} 页 / 块 {block_index + 1}",
                        text=text,
                        confidence=0.6 if is_long else 0.88,
                    )
                )
                created += 1
            if created == 0:
                text = str(page.get_text("text")).strip()
                if text:
                    fragments.append(
                        ParsedFragment(
                            locator_type="pdf_page",
                            locator={
                                "page": page_index + 1,
                                "width": round(rect.width, 2),
                                "height": round(rect.height, 2),
                                "long_canvas": is_long,
                            },
                            node_path=f"第 {page_index + 1} 页",
                            text=text,
                            confidence=0.6 if is_long else 0.85,
                        )
                    )
                elif is_long:
                    fragments.append(
                        ParsedFragment(
                            locator_type="pdf_page",
                            locator={
                                "page": page_index + 1,
                                "width": round(rect.width, 2),
                                "height": round(rect.height, 2),
                                "long_canvas": True,
                                "needs_ocr": True,
                            },
                            node_path=f"第 {page_index + 1} 页（长画布，待 OCR）",
                            text="",
                            confidence=0.2,
                        )
                    )
    return ParseResult(doc_type="pdf", fragments=fragments, meta=meta)


def parse_docx(path: Path) -> ParseResult:
    import docx

    document = docx.Document(str(path))
    fragments: list[ParsedFragment] = []
    for index, paragraph in enumerate(document.paragraphs):
        text = paragraph.text.strip()
        if not text:
            continue
        fragments.append(
            ParsedFragment(
                locator_type="docx_paragraph",
                locator={
                    "paragraph": index,
                    "style": paragraph.style.name if paragraph.style else None,
                },
                node_path=f"段落 {index}",
                text=text,
                confidence=0.9,
            )
        )
    for table_index, table in enumerate(document.tables):
        for row_index, row in enumerate(table.rows):
            cells = [cell.text.strip() for cell in row.cells]
            text = " | ".join(cell for cell in cells if cell)
            if not text:
                continue
            fragments.append(
                ParsedFragment(
                    locator_type="docx_table_row",
                    locator={"table": table_index, "row": row_index, "cells": cells},
                    node_path=f"表格 {table_index} 第 {row_index + 1} 行",
                    text=text,
                    confidence=0.85,
                )
            )
    return ParseResult(
        doc_type="docx",
        fragments=fragments,
        meta={"paragraphs": len(document.paragraphs), "tables": len(document.tables)},
    )


def parse_xlsx(path: Path) -> ParseResult:
    from openpyxl import load_workbook

    fragments: list[ParsedFragment] = []
    workbook = load_workbook(str(path), read_only=True, data_only=True)
    meta: dict[str, Any] = {"sheets": workbook.sheetnames}
    for sheet in workbook.worksheets:
        header: list[str] = []
        for row_index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
            if row_index > 2000:
                break
            values = ["" if value is None else str(value).strip() for value in row]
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
                    locator_type="xlsx_row",
                    locator={
                        "sheet": sheet.title,
                        "row": row_index,
                        "cells": values,
                        "header": header,
                    },
                    node_path=f"{sheet.title} 第 {row_index} 行",
                    text=text,
                    confidence=0.85,
                )
            )
    workbook.close()
    return ParseResult(doc_type="xlsx", fragments=fragments, meta=meta)


def parse_text(path: Path, doc_type: str) -> ParseResult:
    text = path.read_text("utf-8", errors="ignore")
    fragments: list[ParsedFragment] = []
    for line_index, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if len(stripped) < 2:
            continue
        fragments.append(
            ParsedFragment(
                locator_type="text_line",
                locator={"line": line_index},
                node_path=f"第 {line_index} 行",
                text=stripped,
                confidence=0.9,
            )
        )
    return ParseResult(
        doc_type=doc_type, fragments=fragments, meta={"lines": len(text.splitlines())}
    )


def parse_html(path: Path) -> ParseResult:
    raw = path.read_text("utf-8", errors="ignore")
    text = re.sub(r"<script.*?</script>", " ", raw, flags=re.S | re.I)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    fragments: list[ParsedFragment] = []
    for index, chunk in enumerate(re.split(r"(?<=[。！？；])", text), start=1):
        chunk = chunk.strip()
        if len(chunk) < 6:
            continue
        fragments.append(
            ParsedFragment(
                locator_type="html_chunk",
                locator={"chunk": index},
                node_path=f"片段 {index}",
                text=chunk,
                confidence=0.7,
            )
        )
    return ParseResult(doc_type="html", fragments=fragments, meta={"chars": len(text)})
