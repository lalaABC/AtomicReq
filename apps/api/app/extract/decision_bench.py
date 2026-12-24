from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from app.extract.decision_client import DecisionClient
from app.extract.decision_tasks import TASKS, build_questions, parse_answer

DEFAULT_CASES = Path(__file__).parent / "data" / "decision_bench_seed.jsonl"
DEFAULT_TASKS = list(TASKS)


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * percentile)))
    return ordered[index]


def _macro_f1(pairs: list[tuple[str, str]], labels: set[str]) -> float:
    scores: list[float] = []
    for label in labels:
        tp = sum(1 for expected, predicted in pairs if expected == label and predicted == label)
        fp = sum(1 for expected, predicted in pairs if expected != label and predicted == label)
        fn = sum(1 for expected, predicted in pairs if expected == label and predicted != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return round(sum(scores) / len(scores), 4) if scores else 0.0


def _evaluate_case(
    client: DecisionClient,
    case: dict[str, Any],
    task_names: list[str],
    *,
    think_mode: str,
    gate: float | None,
    think_budget: int | None,
) -> list[dict[str, Any]]:
    state = f"原文：{case['text']}\n上下文：{case.get('context') or '无'}"
    questions = build_questions(task_names)
    started = time.perf_counter()
    response = client.decide(
        state,
        questions,
        think_mode=think_mode,
        gate=gate,
        think_budget=think_budget,
    )
    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    answers = response.get("answers") or {}
    details = []
    for task_name in task_names:
        expected = case["labels"].get(task_name)
        if expected is None:
            continue
        answer = answers.get(task_name)
        if answer is None:
            parsed = {"value": None, "confidence": 0.0}
        else:
            parsed = parse_answer(task_name, answer)
        predicted = parsed["value"]
        details.append(
            {
                "case_id": case["id"],
                "text": case["text"],
                "context": case.get("context") or "",
                "task": task_name,
                "expected": expected,
                "predicted": predicted,
                "correct": predicted == expected,
                "confidence": round(float(parsed.get("confidence") or 0.0), 4),
                "latency_ms": latency_ms,
                "probabilities": json.dumps(parsed.get("probabilities") or {}, ensure_ascii=False),
            }
        )
    return details


def _summarize(details: list[dict[str, Any]], latency_values: list[float]) -> dict[str, Any]:
    tasks: dict[str, Any] = {}
    for task_name in DEFAULT_TASKS:
        rows = [row for row in details if row["task"] == task_name]
        if not rows:
            continue
        pairs = [(str(row["expected"]), str(row["predicted"])) for row in rows]
        correct = sum(1 for expected, predicted in pairs if expected == predicted)
        labels = {expected for expected, _ in pairs}
        summary = {
            "count": len(rows),
            "accuracy": round(correct / len(rows), 4),
            "macro_f1": _macro_f1(pairs, labels),
            "avg_confidence": round(statistics.mean([float(row["confidence"]) for row in rows]), 4),
            "confusion": {},
        }
        for expected, predicted in pairs:
            summary["confusion"].setdefault(expected, {})
            summary["confusion"][expected][predicted] = (
                summary["confusion"][expected].get(predicted, 0) + 1
            )
        if task_name in {"is_requirement", "multiple_behaviors"}:
            summary["false_negatives"] = sum(
                1 for expected, predicted in pairs if expected == "True" and predicted == "False"
            )
            summary["false_positives"] = sum(
                1 for expected, predicted in pairs if expected == "False" and predicted == "True"
            )
        tasks[task_name] = summary
    return {
        "tasks": tasks,
        "latency_ms": {
            "count": len(latency_values),
            "min": round(min(latency_values), 2) if latency_values else 0.0,
            "p50": round(_percentile(latency_values, 0.5), 2),
            "p95": round(_percentile(latency_values, 0.95), 2),
            "max": round(max(latency_values), 2) if latency_values else 0.0,
            "mean": round(statistics.mean(latency_values), 2) if latency_values else 0.0,
        },
    }


def run_benchmark(
    cases: list[dict[str, Any]],
    task_names: list[str],
    *,
    client: DecisionClient | None = None,
    think_mode: str = "never",
    gate: float | None = None,
    think_budget: int | None = None,
    concurrency: int = 1,
) -> dict[str, Any]:
    client = client or DecisionClient()
    started = time.perf_counter()
    all_details: list[dict[str, Any]] = []
    if concurrency <= 1:
        for case in cases:
            all_details.extend(
                _evaluate_case(
                    client,
                    case,
                    task_names,
                    think_mode=think_mode,
                    gate=gate,
                    think_budget=think_budget,
                )
            )
    else:
        with ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = [
                executor.submit(
                    _evaluate_case,
                    client,
                    case,
                    task_names,
                    think_mode=think_mode,
                    gate=gate,
                    think_budget=think_budget,
                )
                for case in cases
            ]
            for future in futures:
                all_details.extend(future.result())
    wall_seconds = round(time.perf_counter() - started, 3)
    unique_latency = {}
    for row in all_details:
        unique_latency[row["case_id"]] = row["latency_ms"]
    summary = _summarize(all_details, list(unique_latency.values()))
    summary.update(
        {
            "case_count": len(cases),
            "concurrency": concurrency,
            "think_mode": think_mode,
            "wall_seconds": wall_seconds,
            "requests_per_second": round(len(cases) / wall_seconds, 3) if wall_seconds else 0.0,
        }
    )
    return {"summary": summary, "details": all_details}


def _write_outputs(result: dict[str, Any], out_dir: Path, prefix: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{prefix}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    details = result["details"]
    if not details:
        return
    with (out_dir / f"{prefix}_details.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(details[0].keys()), quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(details)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Benchmark the LAN decision API against seed cases"
    )
    parser.add_argument("--cases", default=str(DEFAULT_CASES))
    parser.add_argument("--tasks", default=",".join(DEFAULT_TASKS))
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--think-mode", default="never", choices=["never", "auto", "always"])
    parser.add_argument("--gate", type=float, default=None)
    parser.add_argument("--think-budget", type=int, default=None)
    parser.add_argument("--concurrency", type=int, default=1)
    parser.add_argument("--out", default="var/extract/decision_bench")
    parser.add_argument("--prefix", default="seed")
    args = parser.parse_args()

    cases = [
        json.loads(line)
        for line in Path(args.cases).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if args.limit:
        cases = cases[: args.limit]
    task_names = [name.strip() for name in args.tasks.split(",") if name.strip()]
    unknown = [name for name in task_names if name not in TASKS]
    if unknown:
        raise SystemExit(f"Unknown tasks: {unknown}")

    result = run_benchmark(
        cases,
        task_names,
        think_mode=args.think_mode,
        gate=args.gate,
        think_budget=args.think_budget,
        concurrency=args.concurrency,
    )
    _write_outputs(result, Path(args.out), args.prefix)
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    print(f"\nResults written to {Path(args.out)}")


if __name__ == "__main__":
    main()
