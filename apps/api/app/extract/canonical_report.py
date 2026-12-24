"""把规范原子写出 CSV / JSONL 报告。"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from app.extract.canonical_atom import Atom
from app.extract.canonical_lexicon import (
    _BARE_FIELD,
    _CONDITION_ONLY,
    _GENERIC_OBJECT,
    _NON_REQUIREMENT_SECTIONS,
    _NON_REQUIREMENT_TEXT,
    _PROSE_MARKERS,
    _QUOTE_ONLY,
    _STATE_ONLY,
    _VAGUE_MARKERS,
    _is_field_list,
    _is_long_prose,
    action_of,
)
from app.extract.classify_display import DISPLAY_DOMAIN

# ---------------------------------------------------------------------------


def _reject_reason(text: str, context: dict[str, Any]) -> str:
    path = " / ".join(str(part) for part in context.get("path") or [])
    if _NON_REQUIREMENT_SECTIONS.search(path):
        return "non_requirement_section"
    if _QUOTE_ONLY.match(text) or _NON_REQUIREMENT_TEXT.search(text):
        return "quote_or_background"
    if _PROSE_MARKERS.search(text) and not action_of(text):
        return "prose"
    if _BARE_FIELD.match(text) or _CONDITION_ONLY.match(text):
        return "fragment_or_condition"
    if _VAGUE_MARKERS.search(text) and len(text) <= 12:
        return "vague"
    if _is_field_list(text):
        return "field_list"
    if _is_long_prose(text):
        return "prose"
    return ""


CANONICAL_HEADERS = [
    "规范ID",
    "原子名称",
    "原子陈述",
    "模块路径",
    "业务域",
    "角色",
    "终端",
    "需求类型",
    "需求子类",
    "需求形态",
    "条件",
    "固有规则",
    "排除项",
    "验收准则",
    "五维工时",
    "估算来源",
    "质量分",
    "证据数",
    "来源文件数",
    "代表来源",
    "其他来源",
    "变体值",
    "复核状态",
    "复核原因",
    "规范键",
    "聚类ID",
]


def _is_ready(atom: Atom) -> bool:
    if atom.quality < 0.62:
        return False
    if atom.domain == "other" or atom.terminal == "通用":
        return False
    if len(atom.name) < 4:
        return False
    if _VAGUE_MARKERS.search(atom.name) or _PROSE_MARKERS.search(atom.name):
        return False
    if _STATE_ONLY.match(atom.name) and len(atom.name) <= 8:
        return False
    if _GENERIC_OBJECT.match(atom.name):
        return False
    if "multi_action" in atom.reasons or "condition_heavy" in atom.reasons:
        return False
    if atom.terminal_inferred and atom.role_inferred and not atom.module_from_context:
        return False
    return True


def _atom_row(atom: Atom, status: str) -> dict[str, Any]:
    sources = atom.sources.most_common(6)
    return {
        "规范ID": atom.cluster_id,
        "原子名称": atom.name,
        "原子陈述": atom.statement,
        "模块路径": atom.module,
        "业务域": DISPLAY_DOMAIN.get(atom.domain, atom.domain),
        "角色": atom.role,
        "终端": atom.terminal,
        "需求类型": atom.requirement_type,
        "需求子类": atom.subtype,
        "需求形态": atom.form,
        "条件": "；".join(atom.conditions),
        "固有规则": "；".join(atom.rules),
        "排除项": "；".join(atom.exclusions),
        "验收准则": json.dumps(atom.acceptance, ensure_ascii=False),
        "五维工时": json.dumps(atom.estimate, ensure_ascii=False),
        "估算来源": "domain_template",
        "质量分": atom.quality,
        "证据数": atom.evidence_count,
        "来源文件数": len(atom.sources),
        "代表来源": sources[0][0] if sources else "",
        "其他来源": "；".join(source for source, _ in sources[1:]),
        "变体值": "、".join(atom.variants[:8]),
        "复核状态": status,
        "复核原因": "、".join(atom.reasons),
        "规范键": atom.canonical_key,
        "聚类ID": atom.cluster_id,
    }


def _write_csv(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CANONICAL_HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _write_outputs(
    out_dir: Path,
    all_atoms: list[Atom],
    ready_ids: set[int],
    rejected: Counter[str],
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(
        out_dir / "canonical_atoms.csv",
        (_atom_row(atom, "ready_for_review") for atom in all_atoms if id(atom) in ready_ids),
    )
    _write_csv(
        out_dir / "review.csv",
        (_atom_row(atom, "needs_review") for atom in all_atoms if id(atom) not in ready_ids),
    )
    _write_csv(
        out_dir / "all_atoms.csv",
        (
            _atom_row(atom, "ready_for_review" if id(atom) in ready_ids else "needs_review")
            for atom in all_atoms
        ),
    )
    with (out_dir / "canonical_atoms.jsonl").open("w", encoding="utf-8") as handle:
        for atom in all_atoms:
            handle.write(
                json.dumps(
                    {
                        **_atom_row(
                            atom,
                            "ready_for_review" if id(atom) in ready_ids else "needs_review",
                        ),
                        "来源样本": atom.sources.most_common(20),
                        "子项样本": atom.child_ids[:20],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    by_domain: dict[str, list[Atom]] = defaultdict(list)
    for atom in all_atoms:
        if id(atom) in ready_ids:
            by_domain[atom.domain].append(atom)
    for domain, atoms in by_domain.items():
        _write_csv(
            out_dir / "ready" / f"{domain}_001.csv",
            (_atom_row(atom, "ready_for_review") for atom in atoms),
        )
    with (out_dir / "rejected.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_ALL)
        writer.writerow(["原因", "数量"])
        for reason, count in rejected.most_common():
            writer.writerow([reason, count])
