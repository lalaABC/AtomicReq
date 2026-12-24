from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from app.extract.human_eval_spec import (
    DEFAULT_TASKS,
    HEADERS,
    SCORE_OPTIONS,
    TASK_LABELS,
)


def _style_header(ws, headers: list[str]) -> None:
    fill = PatternFill("solid", fgColor="1F4E78")
    font = Font(color="FFFFFF", bold=True)
    score_fill = PatternFill("solid", fgColor="C55A11")
    for cell in ws[1]:
        cell.fill = score_fill if str(cell.value).endswith("_评分") else fill
        cell.font = font
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 34


def _write_xlsx(review_rows: list[dict[str, Any]], path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.worksheets[0]
    sheet.title = "人工评分"
    sheet.append(HEADERS)
    _style_header(sheet, HEADERS)
    for row in review_rows:
        sheet.append([row.get(header, "") for header in HEADERS])

    widths = {
        "序号": 7,
        "来源": 34,
        "来源类型": 10,
        "原文": 60,
        "上下文": 32,
        "备注": 30,
    }
    for index, header in enumerate(HEADERS, start=1):
        letter = get_column_letter(index)
        sheet.column_dimensions[letter].width = widths.get(header, 16)
    for row in sheet.iter_rows(min_row=2, max_row=sheet.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for row_index in range(2, sheet.max_row + 1):
        sheet.row_dimensions[row_index].height = 64
    sheet.freeze_panes = "F2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}{sheet.max_row}"
    sheet.sheet_view.zoomScale = 90

    validation = DataValidation(type="list", formula1=SCORE_OPTIONS, allow_blank=True)
    sheet.add_data_validation(validation)
    for task in DEFAULT_TASKS:
        header = f"{TASK_LABELS[task]}_评分"
        column = get_column_letter(HEADERS.index(header) + 1)
        validation.add(f"{column}2:{column}{len(review_rows) + 1}")

    summary = workbook.create_sheet("评分汇总")
    summary.append(["决策点", "已评分", "正确", "部分正确", "错误", "加权得分"])
    _style_header(summary, ["决策点", "已评分", "正确", "部分正确", "错误", "加权得分"])
    for row_index, task in enumerate(DEFAULT_TASKS, start=2):
        score_header = f"{TASK_LABELS[task]}_评分"
        column = get_column_letter(HEADERS.index(score_header) + 1)
        summary.cell(row=row_index, column=1, value=TASK_LABELS[task])
        summary.cell(
            row=row_index,
            column=2,
            value=f"=COUNTA('人工评分'!{column}2:{column}{len(review_rows) + 1})",
        )
        summary.cell(
            row=row_index,
            column=3,
            value=f"=COUNTIF('人工评分'!{column}2:{column}{len(review_rows) + 1},\"正确\")",
        )
        summary.cell(
            row=row_index,
            column=4,
            value=f"=COUNTIF('人工评分'!{column}2:{column}{len(review_rows) + 1},\"部分正确\")",
        )
        summary.cell(
            row=row_index,
            column=5,
            value=f"=COUNTIF('人工评分'!{column}2:{column}{len(review_rows) + 1},\"错误\")",
        )
        summary.cell(
            row=row_index,
            column=6,
            value=f"=IF(B{row_index}=0,0,(C{row_index}+0.5*D{row_index})/B{row_index})",
        )
    summary.column_dimensions["A"].width = 18
    for letter in ("B", "C", "D", "E", "F"):
        summary.column_dimensions[letter].width = 12

    guide = workbook.create_sheet("评分说明")
    guide.column_dimensions["A"].width = 100
    guide["A1"] = "人工评估说明"
    guide["A1"].font = Font(bold=True, size=14)
    lines = [
        "1. 只评分“评分”列；模型预测和置信度列不要修改。",
        "2. 评分标准：正确=模型判断与你的判断一致；部分正确=方向对但标签/范围需要修正；"
        "错误=明显不一致；无法判断=原文信息不足，不能评价。",
        "3. 如果模型错误，请在“正确标签”列写下你认为正确的标签，便于分析错误类型。",
        "4. 如果原文本身信息不足，模型选择“未知/无法判断”应视为正确。",
        "5. 评分完成后运行 score 命令汇总；不要删除或重命名列。",
        "6. 本表不会写入数据库，只用于评估决策模型。",
    ]
    for index, line in enumerate(lines, start=3):
        guide[f"A{index}"] = line
        guide[f"A{index}"].alignment = Alignment(wrap_text=True, vertical="top")
        guide.row_dimensions[index].height = 42

    workbook.save(path)


def _write_csv(review_rows: list[dict[str, Any]], path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADERS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(review_rows)


def _write_outputs(
    review_rows: list[dict[str, Any]],
    model_outputs: list[dict[str, Any]],
    meta: dict[str, Any],
    out_dir: Path,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_xlsx(review_rows, out_dir / "review_sheet.xlsx")
    _write_csv(review_rows, out_dir / "review_sheet.csv")
    with (out_dir / "model_outputs.jsonl").open("w", encoding="utf-8") as handle:
        for row in model_outputs:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out_dir / "manifest.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "README.md").write_text(
        "# 决策模型人工评估包\n\n"
        "1. 打开 `review_sheet.xlsx`，只填写每个决策点的“评分”列。\n"
        "2. 评分：正确 / 部分正确 / 错误 / 无法判断。\n"
        "3. 模型错误时，在“正确标签”列写下你的判断。\n"
        "4. 完成后运行：\n\n"
        "```bash\n"
        "cd apps/api\n"
        "../../.venv/bin/python -m app.extract.human_eval score \\\n"
        "  --input var/extract/human_eval/review_sheet.xlsx \\\n"
        "  --out var/extract/human_eval\n"
        "```\n",
        encoding="utf-8",
    )
