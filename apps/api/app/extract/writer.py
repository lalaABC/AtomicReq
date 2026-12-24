"""Write extraction candidates to CSV/JSONL plus supporting evidence files."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.extract.classify_display import (
    DISPLAY_ACTION,
    DISPLAY_ATOMICITY,
    DISPLAY_DOMAIN,
    DISPLAY_FORM,
    DISPLAY_KIND,
    DISPLAY_MODALITY,
    DISPLAY_REQ_TYPE,
    DISPLAY_RULE_TYPE,
    DISPLAY_SCOPE,
    DISPLAY_SUBTYPE,
)
from app.extract.models import Candidate, QuoteHint

CSV_HEADERS = [
    "候选ID",
    "来源文件",
    "来源类型",
    "SHA256",
    "项目线索",
    "定位方式",
    "定位",
    "原文",
    "规范化文本",
    "内容大类",
    "需求子类",
    "业务域",
    "需求形态",
    "原子性",
    "建议动作",
    "规则类型",
    "适用范围",
    "是否参数化",
    "参数线索",
    "所属流程",
    "关联原子",
    "分类维度",
    "分类值",
    "模块路径",
    "终端",
    "角色",
    "需求类型",
    "情态",
    "业务规则",
    "排除项",
    "验收提示",
    "置信度",
    "复核状态",
    "复核备注",
    "拆分建议",
    "重复于",
]


def _join(values: list[str]) -> str:
    return "、".join(str(value) for value in values if value)


def candidate_row(candidate: Candidate) -> dict[str, Any]:
    secondary = candidate.secondary_kinds
    split = " + ".join(DISPLAY_KIND.get(kind, kind) for kind in secondary)
    return {
        "候选ID": candidate.candidate_id,
        "来源文件": candidate.source_file,
        "来源类型": candidate.source_type,
        "SHA256": candidate.source_sha256,
        "项目线索": candidate.project_hint,
        "定位方式": candidate.locator_type,
        "定位": candidate.locator_text,
        "原文": candidate.raw_text,
        "规范化文本": candidate.statement,
        "内容大类": DISPLAY_KIND.get(candidate.content_kind, candidate.content_kind),
        "需求子类": DISPLAY_SUBTYPE.get(
            candidate.requirement_subtype, candidate.requirement_subtype
        ),
        "业务域": DISPLAY_DOMAIN.get(candidate.business_domain, candidate.business_domain),
        "需求形态": DISPLAY_FORM.get(candidate.requirement_form, candidate.requirement_form),
        "原子性": DISPLAY_ATOMICITY.get(candidate.atomicity, candidate.atomicity),
        "建议动作": DISPLAY_ACTION.get(candidate.suggested_action, candidate.suggested_action),
        "规则类型": DISPLAY_RULE_TYPE.get(candidate.rule_type, candidate.rule_type),
        "适用范围": DISPLAY_SCOPE.get(candidate.scope, candidate.scope),
        "是否参数化": "是" if candidate.parameterized else "否",
        "参数线索": json.dumps(candidate.parameter_clues, ensure_ascii=False),
        "所属流程": candidate.related_process,
        "关联原子": candidate.related_atom,
        "分类维度": candidate.taxonomy_dimension,
        "分类值": candidate.taxonomy_value,
        "模块路径": candidate.module_path,
        "终端": _join(candidate.terminals),
        "角色": _join(candidate.roles),
        "需求类型": DISPLAY_REQ_TYPE.get(candidate.req_type, candidate.req_type),
        "情态": DISPLAY_MODALITY.get(candidate.modality, candidate.modality),
        "业务规则": _join(candidate.rules),
        "排除项": _join(candidate.exclusions),
        "验收提示": _join(candidate.acceptance_hint),
        "置信度": candidate.confidence,
        "复核状态": "待复核" if candidate.needs_review else "通过",
        "复核备注": candidate.review_note,
        "拆分建议": f"建议同时建立：{split}" if split else "",
        "重复于": candidate.duplicate_of,
    }


def write_candidates_csv(candidates: list[Candidate], path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for candidate in candidates:
            writer.writerow(candidate_row(candidate))


def write_subset_csv(candidates: list[Candidate], path: Path, predicate) -> None:
    subset = [candidate for candidate in candidates if predicate(candidate)]
    write_candidates_csv(subset, path)


def write_candidates_jsonl(candidates: list[Candidate], path: Path) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for candidate in candidates:
            payload = candidate.to_dict()
            payload["display"] = {
                "content_kind": DISPLAY_KIND.get(candidate.content_kind, candidate.content_kind),
                "requirement_subtype": DISPLAY_SUBTYPE.get(
                    candidate.requirement_subtype, candidate.requirement_subtype
                ),
                "business_domain": DISPLAY_DOMAIN.get(
                    candidate.business_domain, candidate.business_domain
                ),
                "requirement_form": DISPLAY_FORM.get(
                    candidate.requirement_form, candidate.requirement_form
                ),
                "atomicity": DISPLAY_ATOMICITY.get(candidate.atomicity, candidate.atomicity),
                "suggested_action": DISPLAY_ACTION.get(
                    candidate.suggested_action, candidate.suggested_action
                ),
                "rule_type": DISPLAY_RULE_TYPE.get(candidate.rule_type, candidate.rule_type),
                "scope": DISPLAY_SCOPE.get(candidate.scope, candidate.scope),
            }
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def write_quotes_csv(quotes: list[QuoteHint], path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_ALL)
        writer.writerow(
            [
                "报价ID",
                "来源文件",
                "报价原文",
                "工时下限",
                "工时上限",
                "金额下限",
                "金额上限",
                "币种",
                "置信度",
            ]
        )
        for quote in quotes:
            writer.writerow(
                [
                    quote.quote_id,
                    quote.source_file,
                    quote.raw_text,
                    quote.hours_min,
                    quote.hours_max,
                    quote.price_min,
                    quote.price_max,
                    quote.currency,
                    quote.confidence,
                ]
            )


def write_duplicates_csv(candidates: list[Candidate], path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_ALL)
        writer.writerow(["候选ID", "重复于", "来源文件", "原文", "内容大类"])
        for candidate in candidates:
            writer.writerow(
                [
                    candidate.candidate_id,
                    candidate.duplicate_of,
                    candidate.source_file,
                    candidate.raw_text,
                    DISPLAY_KIND.get(candidate.content_kind, candidate.content_kind),
                ]
            )


SIMPLE_GROUPS = ("A 原子候选", "B 流程/规则候选", "C 非需求/分类", "D 待复核")
SIMPLE_HEADERS = ["编号", "分组", "内容类型", "原文", "建议动作", "理由", "来源文件", "置信度"]


def simple_group(candidate: Candidate) -> str:
    if candidate.content_kind == "atom":
        return "D 待复核" if candidate.needs_review else "A 原子候选"
    if candidate.content_kind in {"business_process", "business_rule"}:
        return "B 流程/规则候选"
    if candidate.content_kind in {"non_requirement", "taxonomy"}:
        return "C 非需求/分类"
    return "D 待复核"


def simple_rows(candidates: list[Candidate]) -> list[dict[str, Any]]:
    ordered = sorted(
        candidates,
        key=lambda item: (
            SIMPLE_GROUPS.index(simple_group(item)),
            -item.confidence,
        ),
    )
    rows = []
    for index, candidate in enumerate(ordered, start=1):
        rows.append(
            {
                "编号": index,
                "分组": simple_group(candidate),
                "内容类型": DISPLAY_KIND.get(candidate.content_kind, candidate.content_kind),
                "原文": candidate.statement,
                "建议动作": DISPLAY_ACTION.get(
                    candidate.suggested_action, candidate.suggested_action
                ),
                "理由": candidate.review_note,
                "来源文件": candidate.source_file,
                "置信度": candidate.confidence,
            }
        )
    return rows


def simple_distribution(candidates: list[Candidate]) -> dict[str, int]:
    return dict(Counter(simple_group(candidate) for candidate in candidates))


def write_simple_review(candidates: list[Candidate], out_dir: Path) -> None:
    rows = simple_rows(candidates)
    with (out_dir / "simple_review.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SIMPLE_HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)

    workbook = Workbook()
    # 新建工作簿必然含首个工作表，用它代替可空的 active
    guide = workbook.worksheets[0]
    guide.title = "说明"
    guide.column_dimensions["A"].width = 22
    guide.column_dimensions["B"].width = 90
    guide["A1"] = "简化复核表"
    guide["A1"].font = Font(bold=True, size=14)
    guide["A3"] = "A 原子候选"
    guide["B3"] = "看起来是可以独立验收的原子需求，优先看这一组。"
    guide["A4"] = "B 流程/规则候选"
    guide["B4"] = "业务流程或可配置规则，不应直接当原子入库，后续单独建流程/规则。"
    guide["A5"] = "C 非需求/分类"
    guide["B5"] = "报价、服务项、公司信息、问卷、标题、模块/字段清单，默认不建原子。"
    guide["A6"] = "D 待复核"
    guide["B6"] = "规则判断不确定，或同时含原子和规则/流程，需要人工判断。"
    guide["A8"] = "分组"
    guide["A8"].font = Font(bold=True)
    guide["B8"] = "数量"
    guide["B8"].font = Font(bold=True)
    for offset, (group, count) in enumerate(simple_distribution(candidates).items(), start=9):
        guide[f"A{offset}"] = group
        guide[f"B{offset}"] = count

    header_fill = PatternFill("solid", fgColor="1F4E78")
    for group in SIMPLE_GROUPS:
        sheet = workbook.create_sheet(group.replace("/", "_"))
        sheet.append(SIMPLE_HEADERS)
        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = Font(color="FFFFFF", bold=True)
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        for row in rows:
            if row["分组"] != group:
                continue
            sheet.append([row[header] for header in SIMPLE_HEADERS])
        widths = {
            "编号": 8,
            "分组": 18,
            "内容类型": 12,
            "原文": 80,
            "建议动作": 14,
            "理由": 30,
            "来源文件": 45,
            "置信度": 10,
        }
        for index, header in enumerate(SIMPLE_HEADERS, start=1):
            from openpyxl.utils import get_column_letter

            sheet.column_dimensions[get_column_letter(index)].width = widths.get(header, 16)
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:H{sheet.max_row}"

    workbook.save(out_dir / "simple_review.xlsx")


def write_manifest(manifest: dict[str, Any], path: Path) -> None:
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def distribution(candidates: list[Candidate]) -> dict[str, Any]:
    return {
        "by_content_kind": dict(Counter(candidate.content_kind for candidate in candidates)),
        "by_action": dict(Counter(candidate.suggested_action for candidate in candidates)),
        "by_source_type": dict(Counter(candidate.source_type for candidate in candidates)),
        "needs_review": sum(1 for candidate in candidates if candidate.needs_review),
    }
