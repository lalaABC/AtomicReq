from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any


def load_projects(source: Path, signals: list[str]) -> dict[str, list[str]]:
    projects: dict[str, list[str]] = {}
    with source.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            path = row.get("path") or []
            text = str(path[-1]).strip() if len(path) >= 3 else ""
            if text and len(text) >= 6 and any(signal in text for signal in signals):
                projects.setdefault(row.get("source_file", "未命名项目"), []).append(text)
    return projects


def make_briefs(
    projects: dict[str, list[str]], seed: int, max_lines: int, count: int
) -> list[dict[str, Any]]:
    pool = list(projects)
    random.Random(seed).shuffle(pool)
    briefs = []
    for name in pool:
        for text in random.Random(seed).sample(projects[name], min(max_lines, len(projects[name]))):
            briefs.append(
                {
                    "brief_id": f"RF-{len(briefs) + 1:03d}",
                    "project": name.split("/")[-1][:60],
                    "text": text,
                }
            )
            if len(briefs) >= count:
                return briefs
    return briefs
