"""Build a pre-import staging area with hard quality gates. No database writes."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from app.extract.batches import BatchWriter
from app.extract.classify import classify_text
from app.extract.classify_patterns import _verb_count, normalize_text
from app.extract.refine import noise_reason
from app.extract.splitter import SPLIT_HEADERS

STAGING_HEADERS = SPLIT_HEADERS + ["质量分", "准备状态", "入库阻断原因", "建议动作"]
KIND_MAP = {"原子需求": "atom", "业务规则": "business_rule", "流程步骤": "process_step"}


def _split_list(value: str) -> list[str]:
    return [item.strip() for item in (value or "").split("、") if item.strip()]


def _row_quality(row: dict[str, Any]) -> float:
    try:
        return float(row.get("质量分") or 0)
    except (TypeError, ValueError):
        return 0.0


def _blocked_reasons(row: dict[str, Any], kind: str, *, reclassified: str) -> list[str]:
    reasons = _base_blocked_reasons(row, kind)
    if kind == "atom":
        reasons.extend(_atom_blocked_reasons(row, reclassified))
    elif kind == "business_rule":
        reasons.extend(_rule_blocked_reasons(row))
    elif kind == "process_step" and not (row.get("步骤序号") or "").strip():
        reasons.append("missing_step_order")
    if _row_quality(row) < 0.80:
        reasons.append("low_quality")
    return reasons


def _base_blocked_reasons(row: dict[str, Any], kind: str) -> list[str]:
    statement = row.get("子内容", "")
    reasons: list[str] = []
    noise = noise_reason(statement, kind if kind != "process_step" else "business_process")
    if noise:
        reasons.append(f"noise:{noise}")
    if len(statement.strip()) < 6:
        reasons.append("too_short")
    return reasons


def _atom_blocked_reasons(row: dict[str, Any], reclassified: str) -> list[str]:
    statement = row.get("子内容", "")
    reasons: list[str] = []
    if _verb_count(statement) == 0:
        reasons.append("no_action")
    module = (row.get("模块路径") or "").strip()
    if not module or re.match(
        r"^(第\s*\d+\s*页|块\s*\d+|段落\s*\d+|Sheet|第\s*\d+\s*行|画布\s*\d+)",
        module,
        re.I,
    ):
        reasons.append("missing_module")
    if not _split_list(row.get("终端", "")):
        reasons.append("missing_terminal")
    if not _split_list(row.get("角色", "")):
        reasons.append("missing_role")
    if reclassified in {"business_rule", "business_process"}:
        reasons.append(f"reclassify:{reclassified}")
    return reasons


def _rule_blocked_reasons(row: dict[str, Any]) -> list[str]:
    reasons = []
    if not (row.get("规则类型") or "").strip():
        reasons.append("missing_rule_type")
    if not (row.get("适用范围") or "").strip():
        reasons.append("missing_scope")
    return reasons


def build_staging(out_dir: Path, *, batch_size: int = 50000) -> dict[str, Any]:
    refined = out_dir / "refined"
    staging = out_dir / "staging"
    ready_dir = staging / "ready"
    blocked_dir = staging / "blocked"
    ready_dir.mkdir(parents=True, exist_ok=True)
    blocked_dir.mkdir(parents=True, exist_ok=True)

    ready_writers: dict[str, BatchWriter] = {}
    blocked_writer = BatchWriter(blocked_dir, "blocked", STAGING_HEADERS, batch_size)
    counts = Counter()
    blocked_reasons = Counter()
    seen = set()

    for kind_name, subdir in (
        ("atom", "atoms_core"),
        ("atom", "atoms_coarse"),
        ("business_rule", "rules"),
        ("process_step", "process_steps"),
    ):
        for path in sorted((refined / subdir).glob("*.csv")):
            with path.open(encoding="utf-8-sig") as handle:
                for row in csv.DictReader(handle):
                    statement = row.get("子内容", "")
                    key = normalize_text(statement)
                    if not key:
                        counts["blocked"] += 1
                        blocked_reasons["empty"] += 1
                        continue
                    if key in seen:
                        counts["duplicates"] += 1
                        continue
                    seen.add(key)

                    classified = classify_text(statement, module_path=row.get("模块路径", ""))
                    reasons = _blocked_reasons(
                        row, kind_name, reclassified=classified["content_kind"]
                    )
                    out = {header: row.get(header, "") for header in SPLIT_HEADERS}
                    out["质量分"] = row.get("质量分", "")
                    if reasons:
                        out["准备状态"] = "blocked"
                        out["入库阻断原因"] = "、".join(reasons)
                        out["建议动作"] = (
                            "重分类"
                            if any(reason.startswith("reclassify:") for reason in reasons)
                            else "补字段/再拆分/人工确认"
                        )
                        blocked_writer.write(out)
                        counts["blocked"] += 1
                        for reason in reasons:
                            blocked_reasons[reason] += 1
                    else:
                        out["准备状态"] = "ready_for_review"
                        out["入库阻断原因"] = ""
                        out["建议动作"] = "人工确认后可入库"
                        writer = ready_writers.get(kind_name)
                        if writer is None:
                            writer = BatchWriter(ready_dir, kind_name, STAGING_HEADERS, batch_size)
                            ready_writers[kind_name] = writer
                        writer.write(out)
                        counts[f"ready_{kind_name}"] += 1

    for writer in ready_writers.values():
        writer.close()
    blocked_writer.close()

    index = {
        "counts": dict(counts),
        "blocked_reasons": dict(blocked_reasons),
        "ready": {kind: writer.files for kind, writer in sorted(ready_writers.items())},
        "blocked": blocked_writer.files,
    }
    (staging / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (staging / "README.md").write_text(
        "# 入库前暂存区\n\n"
        "本目录**没有写数据库**。只有 `ready_for_review` 才允许进入后续人工确认/入库流程。\n\n"
        "- `ready/atom_001.csv`：字段完整、无明显噪声、质量分达标的原子候选。\n"
        "- `ready/business_rule_001.csv`：规则候选。\n"
        "- `ready/process_step_001.csv`：流程步骤候选。\n"
        "- `blocked/blocked_001.csv`：未达入库标准的候选，带 `入库阻断原因`。\n"
        "- `index.json`：数量与阻断原因统计。\n\n"
        "门禁：来源/定位保留、句子可读、原子有动作/模块/终端/角色、规则有类型/范围、"
        "质量分 >= 0.72、无技术参数/字段清单/状态清单/重复项。\n",
        encoding="utf-8",
    )
    return index


def main() -> None:
    parser = argparse.ArgumentParser(description="Build pre-import staging with quality gates")
    parser.add_argument("--out", default="var/extract/full")
    parser.add_argument("--batch-size", type=int, default=50000)
    args = parser.parse_args()
    print(
        json.dumps(
            build_staging(Path(args.out), batch_size=args.batch_size),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
