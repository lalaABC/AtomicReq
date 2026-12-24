from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from app.extract.decision_client import DecisionAPIError, DecisionClient
from app.extract.decision_tasks import TASKS, build_questions, parse_answer
from app.extract.human_eval_scoring import (
    _read_review,
    summarize_scores,
)
from app.extract.human_eval_spec import (
    DEFAULT_CASES,
    DEFAULT_TASKS,
    DISPLAY_VALUES,
    TASK_LABELS,
)
from app.extract.human_eval_workbook import (
    _write_outputs,
)


def _confidence(task: str, parsed: dict[str, Any]) -> float:
    if task == "is_requirement":
        probability = float(parsed.get("probability") or 0.0)
        return probability if parsed.get("value") else 1.0 - probability
    return float(parsed.get("confidence") or 0.0)


def _display(task: str, value: Any) -> str:
    if task == "is_requirement":
        return "是" if value else "否"
    return DISPLAY_VALUES.get(task, {}).get(value, str(value))


def _load_cases(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def build_review(
    cases: list[dict[str, Any]],
    *,
    client: DecisionClient | None = None,
    tasks: list[str] | None = None,
    think_mode: str = "never",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    client = client or DecisionClient()
    task_names = tasks or DEFAULT_TASKS
    questions = build_questions(task_names)
    review_rows: list[dict[str, Any]] = []
    model_outputs: list[dict[str, Any]] = []
    latencies: list[float] = []

    for index, case in enumerate(cases, start=1):
        state = f"原文：{case['text']}\n上下文：{case.get('context') or '无'}"
        started = time.perf_counter()
        error = ""
        response: dict[str, Any] = {}
        parsed_tasks: dict[str, Any] = {}
        try:
            response = client.decide(state, questions, think_mode=think_mode)
            answers = response.get("answers") or {}
            for task in task_names:
                answer = answers.get(task)
                parsed_tasks[task] = (
                    parse_answer(task, answer) if answer is not None else {"value": None}
                )
        except (DecisionAPIError, httpx.HTTPError) as exc:  # type: ignore[name-defined]
            error = str(exc)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        latencies.append(latency_ms)

        row: dict[str, Any] = {
            "序号": index,
            "来源": case.get("source_file") or "种子样本",
            "来源类型": case.get("source_type") or "",
            "原文": case["text"],
            "上下文": case.get("context") or "",
        }
        for task in task_names:
            label = TASK_LABELS[task]
            parsed = parsed_tasks.get(task) or {"value": None}
            row[f"{label}_模型"] = _display(task, parsed.get("value")) if not error else "调用失败"
            row[f"{label}_置信度"] = round(_confidence(task, parsed), 3) if not error else ""
            row[f"{label}_评分"] = ""
            row[f"{label}_正确标签"] = ""
        row["备注"] = ""
        review_rows.append(row)
        model_outputs.append(
            {
                "case_id": case["id"],
                "origin": case.get("origin"),
                "source_file": case.get("source_file"),
                "source_type": case.get("source_type"),
                "text": case["text"],
                "context": case.get("context"),
                "tasks": parsed_tasks,
                "model": response.get("model"),
                "usage": response.get("usage"),
                "latency_ms": latency_ms,
                "error": error or None,
            }
        )

    model_name = "unknown"
    try:
        model_name = (client.models().get("models") or [{}])[0].get("name", "unknown")
    except Exception:
        pass
    meta = {
        "generated_at": datetime.now(UTC).isoformat(),
        "model": model_name,
        "think_mode": think_mode,
        "case_count": len(cases),
        "tasks": task_names,
        "latency_ms": {
            "p50": round(statistics.median(latencies), 2) if latencies else 0.0,
            "max": round(max(latencies), 2) if latencies else 0.0,
            "mean": round(statistics.mean(latencies), 2) if latencies else 0.0,
        },
    }
    return review_rows, model_outputs, meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Build or score a human evaluation workbook")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="Call the decision model and build a review workbook")
    build.add_argument("--cases", default=str(DEFAULT_CASES))
    build.add_argument("--tasks", default=",".join(DEFAULT_TASKS))
    build.add_argument("--limit", type=int, default=None)
    build.add_argument("--think-mode", default="never", choices=["never", "auto", "always"])
    build.add_argument("--out", default="var/extract/human_eval")

    score = sub.add_parser("score", help="Summarize a filled review workbook")
    score.add_argument("--input", required=True)
    score.add_argument("--out", default="var/extract/human_eval")

    args = parser.parse_args()
    if args.command == "build":
        cases = _load_cases(Path(args.cases))
        if args.limit:
            cases = cases[: args.limit]
        tasks = [name.strip() for name in args.tasks.split(",") if name.strip()]
        unknown = [name for name in tasks if name not in TASKS]
        if unknown:
            raise SystemExit(f"Unknown tasks: {unknown}")
        review_rows, model_outputs, meta = build_review(
            cases, tasks=tasks, think_mode=args.think_mode
        )
        _write_outputs(review_rows, model_outputs, meta, Path(args.out))
        print(json.dumps(meta, ensure_ascii=False, indent=2))
        print(f"\nReview workbook written to {Path(args.out) / 'review_sheet.xlsx'}")
        return

    rows = _read_review(Path(args.input))
    summary = summarize_scores(rows)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "human_eval_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (out_dir / "human_eval_summary.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "决策点",
                "已评分",
                "正确",
                "部分正确",
                "错误",
                "加权准确率",
                "精确准确率",
                "平均置信度",
            ]
        )
        for task in DEFAULT_TASKS:
            item = summary["tasks"].get(task) or {}
            if not item.get("count"):
                continue
            writer.writerow(
                [
                    TASK_LABELS[task],
                    item["count"],
                    item["correct"],
                    item["partial"],
                    item["wrong"],
                    item["weighted_accuracy"],
                    item["exact_accuracy"],
                    item["avg_confidence"],
                ]
            )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nSummary written to {out_dir}")


if __name__ == "__main__":
    main()
