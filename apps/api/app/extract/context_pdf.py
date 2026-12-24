"""PDF hierarchy rebuild: mind-map connectors and outline fallback."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from app.extract.context_text import Context, _context_from_path, _meaningful_path


def _point_list(item: Any) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for value in item[1:]:
        if hasattr(value, "x"):
            points.append((round(float(value.x), 2), round(float(value.y), 2)))
        elif isinstance(value, (tuple, list)):
            points.extend(
                (round(float(point.x), 2), round(float(point.y), 2))
                for point in value
                if hasattr(point, "x")
            )
    return points


def _pdf_blocks(page: Any) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    for index, block in enumerate(page.get_text("blocks")):
        text = str(block[4]).strip() if len(block) > 4 else ""
        if not text:
            continue
        x0, y0, x1, y1 = (float(value) for value in block[:4])
        blocks.append(
            {
                "index": index,
                "bbox": (x0, y0, x1, y1),
                "cy": (y0 + y1) / 2,
                "text": text.replace("\n", " "),
            }
        )
    return blocks


def _pdf_parent_map(page: Any, blocks: list[dict[str, Any]]) -> dict[int, int]:
    """Recover parent edges from mind-map connector drawings.

    Connectors are short orthogonal paths between a parent's right edge and a
    child's left edge.  Each drawing is handled independently; the left/right
    endpoints are matched to the nearest block on the corresponding side.
    """

    edges: dict[tuple[int, int], float] = {}
    try:
        drawings = page.get_drawings()
    except Exception:
        drawings = []
    for drawing in drawings[:8000]:
        edge = _drawing_edge(drawing, blocks)
        if edge:
            key, score = edge
            if key not in edges or score < edges[key]:
                edges[key] = score

    best_parent: dict[int, tuple[float, int]] = {}
    for (parent, child), score in edges.items():
        if child not in best_parent or score < best_parent[child][0]:
            best_parent[child] = (score, parent)
    return {child: parent for child, (_, parent) in best_parent.items()}


def _drawing_edge(
    drawing: dict[str, Any], blocks: list[dict[str, Any]]
) -> tuple[tuple[int, int], float] | None:
    if drawing.get("type") != "s":
        return None
    points = [point for item in drawing.get("items", []) for point in _point_list(item)]
    if len(points) < 2:
        return None
    left = min(points, key=lambda point: point[0])
    right = max(points, key=lambda point: point[0])
    if abs(left[0] - right[0]) < 5:
        return None
    for parent_side, parent_point, child_point in ((True, left, right), (False, right, left)):
        parent = _nearest_pdf_block(blocks, parent_point, parent_side)
        child = _nearest_pdf_block(blocks, child_point, not parent_side)
        if parent and child and parent[1] != child[1]:
            return (parent[1], child[1]), parent[0] + child[0]
    return None


def _nearest_pdf_block(
    blocks: list[dict[str, Any]], point: tuple[float, float], parent_side: bool
) -> tuple[float, int] | None:
    best = None
    for block in blocks:
        x0, _y0, x1, _y1 = block["bbox"]
        edge = x1 if parent_side else x0
        dx = abs(edge - point[0])
        dy = abs(block["cy"] - point[1])
        near_edge = point[0] >= x1 - 3 if parent_side else point[0] <= x0 + 3
        if near_edge and dx <= 24 and dy <= 22:
            score = dx + dy * 1.5
            if best is None or score < best[0]:
                best = (score, block["index"])
    return best


def _pdf_paths(page: Any, blocks: list[dict[str, Any]]) -> dict[int, list[str]]:
    parent_map = _pdf_parent_map(page, blocks)
    by_index = {block["index"]: block for block in blocks}
    paths: dict[int, list[str]] = {}
    for block in blocks:
        chain: list[str] = []
        seen: set[int] = set()
        current = block["index"]
        while current in parent_map and current not in seen and len(chain) < 12:
            seen.add(current)
            current = parent_map[current]
            parent = by_index.get(current)
            if parent:
                chain.append(parent["text"])
        chain.reverse()
        chain.append(block["text"])
        paths[block["index"]] = _meaningful_path(chain)
    return paths


def _pdf_toc_paths(document: Any, pages: set[int]) -> dict[int, list[str]]:
    """Use PDF bookmarks as section paths for non-mind-map documents."""
    try:
        toc = document.get_toc(simple=True)
    except Exception:
        toc = []
    by_page: dict[int, list[tuple[int, str]]] = defaultdict(list)
    for level, title, page in toc:
        if page and title:
            by_page[int(page)].append((int(level), str(title)))

    current: list[str] = []
    result: dict[int, list[str]] = {}
    for page_index in range(1, (max(pages) if pages else 0) + 1):
        for level, title in sorted(by_page.get(page_index, [])):
            current = current[: max(0, level - 1)]
            current.append(title)
        if page_index in pages:
            result[page_index] = list(current)
    return result


def _pdf_contexts(
    source_file: str,
    full_path: Path,
    records: list[dict[str, Any]],
) -> dict[str, Context]:
    import pymupdf

    by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        locator = record.get("locator") or {}
        page = int(locator.get("page") or 1)
        by_page[page].append(record)

    result: dict[str, Context] = {}
    with pymupdf.open(full_path) as document:
        toc_paths = _pdf_toc_paths(document, set(by_page))
        for page_number, page_records in by_page.items():
            if page_number < 1 or page_number > document.page_count:
                continue
            page = document.load_page(page_number - 1)
            blocks = _pdf_blocks(page)
            block_paths = _pdf_paths(page, blocks)
            by_block = {block["index"]: block_paths.get(block["index"], []) for block in blocks}
            toc_path = toc_paths.get(page_number, [])
            for record in page_records:
                locator = record.get("locator") or {}
                block_index = locator.get("block")
                path: list[str] = []
                source = "pdf_fallback"
                confidence = 0.35
                if block_index is not None and int(block_index) in by_block:
                    path = by_block[int(block_index)]
                    source = "pdf_connectors"
                    confidence = 0.82
                if len(path) <= 1 and toc_path:
                    path = toc_path + path
                    source = "pdf_toc"
                    confidence = 0.8
                if not path:
                    path = [record.get("source_title") or ""]
                result[record["candidate_id"]] = _context_from_path(
                    record["candidate_id"], source_file, path, source, confidence
                )
    return result
