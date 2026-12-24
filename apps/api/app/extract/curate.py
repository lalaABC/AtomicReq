"""Finalize semantically reviewed atoms and attach estimates/acceptance.

The semantic review stage only rewrites the four human-facing fields
(statement / module / role / terminal).  This module joins the reviewed rows
back to the machine canonical catalog so the original conditions, rules,
acceptance, estimate, provenance and canonical key are preserved.

Read-only: no database access.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from app.extract.canonical_infer import _acceptance, _estimate
from app.extract.canonical_lexicon import action_of

_ROLE_MAP = {
    "会员用户": "用户",
    "微信用户": "用户",
    "教练员": "教练",
    "授课教师": "教师",
}
_TERMINAL_MAP = {
    "WEB后台": "PC后台",
    "web后台": "PC后台",
    "总管理后台": "PC后台",
    "服务中心WEB后台": "PC后台",
}
_DUP_WORDS = re.compile(r"(后台|小程序|APP|app|商家|用户|提交|支付|订单){2,}")

HEADERS = [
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


def _clean_statement(text: str) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip(" ，,；;。")
    text = _DUP_WORDS.sub(lambda match: match.group(1), text)
    return text


def _clean_module(text: str) -> str:
    parts = [part.strip() for part in str(text or "").split("/") if part.strip()]
    parts = [re.sub(r"^\d+[.、]\s*", "", part) for part in parts]
    return " / ".join(parts[:3])


def _name(statement: str, role: str) -> str:
    name = statement
    for prefix in (
        f"{role}在",
        f"{role}可",
        role,
        "用户可在",
        "用户可",
        "管理员在",
        "商家在",
        "员工在",
        "企业在",
    ):
        if name.startswith(prefix):
            name = name[len(prefix) :]
            break
    name = re.sub(r"^(?:小程序|APP|H5|PC后台|PC网站|商家端|PDA|大屏|服务端|通用)", "", name).strip(
        " ，,；;。"
    )
    return (name or statement)[:60]


def finalize(curated_path: Path, canonical_path: Path, out_dir: Path) -> dict[str, Any]:
    canonical: dict[str, dict[str, str]] = {}
    with canonical_path.open(encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            canonical[row["规范ID"]] = row

    rows: list[dict[str, Any]] = []
    missing: list[str] = []
    roles = Counter()
    terminals = Counter()
    with curated_path.open(encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            source = canonical.get(row["id"])
            if source is None:
                missing.append(row["id"])
                continue
            statement = _clean_statement(row["statement"])
            role = _ROLE_MAP.get(row["role"], row["role"])
            terminal = _TERMINAL_MAP.get(row["terminal"], row["terminal"])
            module = _clean_module(row["module"])
            action = action_of(statement) or "管理"
            domain_en = source.get("规范键", "").split("|")[0] or "other"
            estimate = _estimate(domain_en, action, statement)
            acceptance = _acceptance(action, statement)
            roles[role] += 1
            terminals[terminal] += 1
            rows.append(
                {
                    "规范ID": row["id"],
                    "原子名称": _name(statement, role),
                    "原子陈述": statement,
                    "模块路径": module,
                    "业务域": source.get("业务域", ""),
                    "角色": role,
                    "终端": terminal,
                    "需求类型": source.get("需求类型", ""),
                    "需求子类": source.get("需求子类", ""),
                    "需求形态": source.get("需求形态", ""),
                    "条件": source.get("条件", ""),
                    "固有规则": source.get("固有规则", ""),
                    "排除项": source.get("排除项", ""),
                    "验收准则": json.dumps(acceptance, ensure_ascii=False),
                    "五维工时": json.dumps(estimate, ensure_ascii=False),
                    "估算来源": "domain_template",
                    "质量分": source.get("质量分", ""),
                    "证据数": source.get("证据数", row.get("evidence", "")),
                    "来源文件数": source.get("来源文件数", ""),
                    "代表来源": source.get("代表来源", row.get("source", "")),
                    "其他来源": source.get("其他来源", ""),
                    "变体值": source.get("变体值", ""),
                    "复核状态": "semantic_reviewed",
                    "复核原因": "语义复核通过；工时/验收为模板补齐",
                    "规范键": source.get("规范键", ""),
                    "聚类ID": source.get("聚类ID", row["id"]),
                }
            )

    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "curated_atoms_final.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)

    manifest = {
        "curated_rows": len(rows),
        "missing_canonical": len(missing),
        "missing_ids": missing[:20],
        "by_role": dict(roles.most_common()),
        "by_terminal": dict(terminals.most_common()),
        "database_writes": 0,
    }
    (out_dir / "curated_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Finalize semantically reviewed atoms")
    parser.add_argument("--curated", default="var/extract/full/curated/curated_atoms_all.csv")
    parser.add_argument("--canonical", default="var/extract/full/canonical/all_atoms.csv")
    parser.add_argument("--out", default="var/extract/full/curated")
    args = parser.parse_args()
    print(
        json.dumps(
            finalize(Path(args.curated), Path(args.canonical), Path(args.out)),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
