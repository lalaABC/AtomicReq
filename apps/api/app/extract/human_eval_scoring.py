from __future__ import annotations

import csv
import statistics
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from app.extract.human_eval_spec import DEFAULT_TASKS, SCORE_VALUES, TASK_LABELS


def _score_value(value: Any) -> float | None:
    text = str(value or "").strip()
    if text in SCORE_VALUES:
        return SCORE_VALUES[text]
    if text in {"1", "1.0"}:
        return 1.0
    if text in {"0.5", ".5"}:
        return 0.5
    if text in {"0", "0.0"}:
        return 0.0
    return None


def _read_review(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".xlsx":
        workbook = load_workbook(path, read_only=True, data_only=True)
        sheet = workbook["人工评分"]
        rows = list(sheet.iter_rows(values_only=True))
        headers = [str(value) for value in rows[0]]
        return [dict(zip(headers, row, strict=False)) for row in rows[1:]]
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _scored_rows(rows, label):
    from app.extract.human_eval_helpers import scored_rows

    return scored_rows(rows, label)


def _confidence_distribution(scored):
    from app.extract.human_eval_helpers import confidence_distribution

    return confidence_distribution(scored)


def summarize_scores(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {"tasks": {}, "errors": []}
    for task in DEFAULT_TASKS:
        label = TASK_LABELS[task]
        scored = _scored_rows(rows, label)
        if not scored:
            summary["tasks"][task] = {"count": 0, "weighted_accuracy": None}
            continue
        correct = sum(1 for item in scored if item["score"] == 1.0)
        partial = sum(1 for item in scored if item["score"] == 0.5)
        wrong = sum(1 for item in scored if item["score"] == 0.0)
        confidences, bins = _confidence_distribution(scored)
        summary["tasks"][task] = {
            "count": len(scored),
            "correct": correct,
            "partial": partial,
            "wrong": wrong,
            "weighted_accuracy": round((correct + 0.5 * partial) / len(scored), 4),
            "exact_accuracy": round(correct / len(scored), 4),
            "avg_confidence": round(statistics.mean(confidences), 4) if confidences else None,
            "calibration": {
                bucket: {
                    "count": entry["count"],
                    "weighted_accuracy": round(entry["score"] / entry["count"], 4),
                }
                for bucket, entry in sorted(bins.items())
            },
        }
        for item in scored:
            if item["score"] < 1.0:
                summary["errors"].append({"task": task, **item})
    return summary
