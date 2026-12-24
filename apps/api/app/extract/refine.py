"""Second-pass refinement over full extraction children. No database access."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from app.extract.batches import BatchWriter
from app.extract.classify_patterns import (
    _TECH_MARKERS,
    _is_list_like,
    _is_status_list,
    _verb_count,
    normalize_text,
)
from app.extract.full_run import _iter_jsonl
from app.extract.splitter import SPLIT_HEADERS, split_row
from app.extract.writer import CSV_HEADERS, candidate_row

REFINED_HEADERS = SPLIT_HEADERS + ["质量分", "淘汰原因"]
GENERIC_LABELS = {
    "功能说明",
    "功能描述",
    "输入账号",
    "查询",
    "展示",
    "列表",
    "详情",
    "配置",
    "设置",
    "管理",
    "登录",
    "注册",
    "订单提醒",
    "待评价",
    "首页",
    "我的",
}
BUSINESS_ANCHORS = re.compile(
    r"用户|订单|商品|支付|退款|会员|客户|员工|商家|审核|提现|充值|积分|优惠券|"
    r"登录|注册|权限|角色|内容|评论|收藏|分享|预约|门店|课程|患者|审批|合同"
)


def noise_reason(statement: str, kind: str) -> str | None:
    text = statement.strip()
    checks = (
        (len(text) < 4, "too_short"),
        (bool(re.fullmatch(r"[\d\s|.,，。;；/\\\-—_]+", text)), "numeric_only"),
        (text.startswith("|") or " | " in text, "table_separator"),
        (bool(re.search(r"HYPERLINK|https?://", text, re.I)), "hyperlink"),
        (_technical_or_contract(text), "technical_or_contract"),
        (
            bool(re.search(r"[（(](输入|显示|选择|单选|多选|勾选|必填)[)）]\s*$", text)),
            "field_label",
        ),
        (bool(_TECH_MARKERS.search(text) and not BUSINESS_ANCHORS.search(text)), "technical"),
        (_is_status_list(text), "status_list"),
        (_is_list_like(text) and _verb_count(text) < 2, "field_list"),
        (len(text) <= 6 and text in GENERIC_LABELS, "generic_label"),
        (kind == "atom" and _verb_count(text) == 0, "no_action"),
        (kind == "atom" and len(text) > 300 and _verb_count(text) < 3, "too_long_unclear"),
    )
    for matched, reason in checks:
        if matched:
            return reason
    return None


def _technical_or_contract(text: str) -> bool:
    return bool(
        re.search(
            r"合同|条款|甲方|乙方|违约|货款|RS-?485|MODBUS|GHz|分辨率|频率范围|波束|固件|Cat1|Payout|Xendit",
            text,
            re.I,
        )
    )


def quality_score(child: dict[str, Any]) -> float:
    score = 0.45
    if child.get("module_path"):
        score += 0.1
    if child.get("terminals"):
        score += 0.08
    if child.get("roles"):
        score += 0.08
    if child.get("business_domain") not in {None, "", "other"}:
        score += 0.08
    if 8 <= len(child.get("child_statement", "")) <= 120:
        score += 0.08
    if _verb_count(child.get("child_statement", "")) >= 1:
        score += 0.08
    if child.get("split_mode") != "none":
        score += 0.05
    return round(min(0.98, score), 3)


def refine(out_dir: Path, *, batch_size: int = 50000) -> dict[str, Any]:
    refined = out_dir / "refined"
    refined.mkdir(parents=True, exist_ok=True)
    atom_core_dir = refined / "atoms_core"
    atom_coarse_dir = refined / "atoms_coarse"
    rule_dir = refined / "rules"
    step_dir = refined / "process_steps"
    review_dir = refined / "review"
    rejected_dir = refined / "rejected"
    for path in (atom_core_dir, atom_coarse_dir, rule_dir, step_dir, review_dir, rejected_dir):
        path.mkdir(parents=True, exist_ok=True)

    core_writers: dict[str, BatchWriter] = {}
    coarse_writers: dict[str, BatchWriter] = {}
    rule_writer = BatchWriter(rule_dir, "rules", REFINED_HEADERS, batch_size)
    step_writer = BatchWriter(step_dir, "process_steps", REFINED_HEADERS, batch_size)
    rejected_writer = BatchWriter(rejected_dir, "rejected_sample", REFINED_HEADERS, 10000)
    counts = Counter()
    reasons = Counter()
    seen = set()

    for child in _iter_jsonl(out_dir / "split_children.jsonl"):
        _refine_child(
            child,
            counts,
            reasons,
            seen,
            rejected_writer,
            rule_writer,
            step_writer,
            core_writers,
            coarse_writers,
            atom_core_dir,
            atom_coarse_dir,
            batch_size,
        )

    for writer in [*core_writers.values(), *coarse_writers.values()]:
        writer.close()
    rule_writer.close()
    step_writer.close()
    rejected_writer.close()

    review_writer = BatchWriter(review_dir, "review", CSV_HEADERS, batch_size)
    for row in _iter_jsonl(out_dir / "review.jsonl"):
        review_writer.write(candidate_row(_candidate_from_dict(row)))
        counts["review"] += 1
    review_writer.close()

    index = {
        "batch_size": batch_size,
        "counts": dict(counts),
        "duplicates": counts["duplicates"],
        "rejected_reasons": dict(reasons),
        "atoms_core": {domain: writer.files for domain, writer in sorted(core_writers.items())},
        "atoms_coarse": {domain: writer.files for domain, writer in sorted(coarse_writers.items())},
        "rules": rule_writer.files,
        "process_steps": step_writer.files,
        "review": review_writer.files,
        "rejected_sample": rejected_writer.files,
    }
    (refined / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (refined / "README.md").write_text(
        "# 第二轮细化结果\n\n"
        "- `atoms_core/`：质量分较高、句子较短、动作明确的原子候选。\n"
        "- `atoms_coarse/`：仍偏粗或包含多个动作的原子候选。\n"
        "- `rules/`：业务规则。\n"
        "- `process_steps/`：流程步骤。\n"
        "- `review/`：待判断候选。\n"
        "- `rejected_sample/`：被过滤的技术参数/字段清单/短标签样本。\n"
        "- `index.json`：数量、淘汰原因和文件清单。\n\n"
        "这是机器初筛，不写数据库；建议先处理 `atoms_core`，再处理 coarse/规则/流程。\n",
        encoding="utf-8",
    )
    return index


def _refine_child(
    child,
    counts,
    reasons,
    seen,
    rejected_writer,
    rule_writer,
    step_writer,
    core_writers,
    coarse_writers,
    atom_core_dir,
    atom_coarse_dir,
    batch_size,
):
    statement = child.get("child_statement", "")
    key = normalize_text(statement)
    if not key:
        counts["rejected"] += 1
        reasons["empty"] += 1
        return
    if key in seen:
        counts["duplicates"] += 1
        return
    seen.add(key)
    kind = child.get("child_kind", "atom")
    reason = noise_reason(statement, kind)
    row = split_row(child)
    row["质量分"] = quality_score(child)
    row["淘汰原因"] = reason or ""
    if reason:
        counts["rejected"] += 1
        reasons[reason] += 1
        if rejected_writer.total < 10000:
            rejected_writer.write(row)
        return
    if kind == "business_rule":
        rule_writer.write(row)
        counts["rules"] += 1
        return
    if kind == "process_step":
        step_writer.write(row)
        counts["process_steps"] += 1
        return
    domain = child.get("business_domain") or "other"
    coarse = (
        row["质量分"] < 0.55
        or len(statement) > 100
        or _verb_count(statement) >= 3
        or (child.get("split_mode") == "none" and child.get("needs_review"))
    )
    writers, target, count_key = (
        (coarse_writers, atom_coarse_dir, "atoms_coarse")
        if coarse
        else (core_writers, atom_core_dir, "atoms_core")
    )
    writer = writers.get(domain)
    if writer is None:
        writer = BatchWriter(target, domain, REFINED_HEADERS, batch_size)
        writers[domain] = writer
    writer.write(row)
    counts[count_key] += 1


def _candidate_from_dict(row: dict[str, Any]):
    from app.extract.models import Candidate

    return Candidate(**row)


def main() -> None:
    parser = argparse.ArgumentParser(description="Refine full extraction children")
    parser.add_argument("--out", default="var/extract/full")
    parser.add_argument("--batch-size", type=int, default=50000)
    args = parser.parse_args()
    print(
        json.dumps(
            refine(Path(args.out), batch_size=args.batch_size),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
