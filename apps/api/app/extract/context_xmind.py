"""XMind paths and the fallback context builder."""

from __future__ import annotations

from typing import Any

from app.extract.context_text import _SHEET_TITLE, Context, _context_from_path


def _xmind_contexts(source_file: str, records: list[dict[str, Any]]) -> dict[str, Context]:
    result: dict[str, Context] = {}
    for record in records:
        node_path = str(record.get("node_path") or record.get("locator", {}).get("path") or "")
        parts = [part.strip() for part in node_path.split(" / ") if part.strip()]
        if parts and _SHEET_TITLE.match(parts[0]):
            parts = parts[1:]
        if not parts:
            parts = [record.get("source_title") or ""]
        result[record["candidate_id"]] = _context_from_path(
            record["candidate_id"], source_file, parts, "xmind_path", 0.92
        )
    return result


def _fallback_context(source_file: str, record: dict[str, Any]) -> Context:
    title = str(record.get("source_title") or "").strip()
    return _context_from_path(
        record["candidate_id"], source_file, [title] if title else [], "fallback", 0.3
    )
