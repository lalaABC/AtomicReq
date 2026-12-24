"""需求方案文档的 docx / xlsx 写出（从 doc_service 拆出，避免单文件膨胀）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.services.common import normalize_acceptance
from app.services.docx_render import _write_docx_section


def write_docx(rendered: dict[str, Any], target: Path) -> None:
    from docx import Document

    if "document" in rendered:
        from app.services.project_export_service import _render_docx

        target.write_bytes(_render_docx(rendered))
        return
    document = Document()
    document.add_heading(f"{rendered['project']['name']}", level=0)
    document.add_paragraph(
        f"{rendered['template']['name']}　项目编号：{rendered['project']['code']}"
    )
    document.add_heading("项目信息", level=1)
    document.add_paragraph(
        f"阶段：{rendered['project'].get('stage') or '—'}　"
        f"行业：{rendered['project'].get('industry') or '—'}　"
        f"地区：{rendered['project'].get('region') or '—'}"
    )
    document.add_heading("需求范围", level=1)
    for section in rendered["sections"]:
        _write_docx_section(document, section)
    document.save(str(target))


def write_xlsx(rendered: dict[str, Any], target: Path) -> None:
    from openpyxl import Workbook

    if "document" in rendered and "sections" not in rendered:
        workbook = Workbook()
        for index, section in enumerate(rendered["document"]["sections"]):
            sheet = workbook.worksheets[0] if not index else workbook.create_sheet()
            sheet.title = section["title"]
            for block in section["blocks"]:
                if block["type"] == "table":
                    sheet.append(block["headers"])
                    for row in block["rows"]:
                        sheet.append(row)
                else:
                    for line in block.get("items") or [block.get("text")]:
                        sheet.append([line])
            for cells in sheet.iter_rows():
                for cell in cells:
                    if cell.data_type == "f":
                        cell.data_type = "s"
        workbook.save(str(target))
        return

    _write_scope_sheet(rendered, target)


def _write_scope_sheet(rendered: dict[str, Any], target: Path) -> None:
    from openpyxl import Workbook

    workbook = Workbook()
    requirements_sheet = workbook.worksheets[0]
    requirements_sheet.title = "需求清单"
    requirements_sheet.append(
        [
            "需求编号",
            "需求名称",
            "原子编号",
            "原子版本",
            "优先级",
            "角色",
            "终端",
            "工时合计",
            "排除项",
        ]
    )
    acceptance_sheet = workbook.create_sheet("验收准则")
    acceptance_sheet.append(["需求编号", "序号", "场景", "前提", "动作", "预期", "分类"])
    case_sheet = workbook.create_sheet("测试用例")
    case_sheet.append(["用例编号", "标题", "前置", "步骤", "预期", "分类", "优先级", "审核状态"])

    for section in rendered["sections"]:
        requirement = section["requirement"]
        version = section.get("atom_version") or {}
        atom = section.get("atom") or {}
        requirements_sheet.append(
            [
                requirement["code"],
                requirement["name"],
                atom.get("code", ""),
                version.get("semver", ""),
                requirement.get("priority", ""),
                requirement.get("role", ""),
                requirement.get("terminal", ""),
                requirement.get("estimate_total", 0),
                " / ".join(map(str, requirement.get("exclusions") or [])),
            ]
        )
        for item in normalize_acceptance(section.get("acceptance")):
            acceptance_sheet.append(
                [
                    requirement["code"],
                    item["seq"],
                    item["scenario"],
                    item.get("given") or "",
                    item.get("when") or "",
                    item.get("then") or "",
                    item.get("category") or "",
                ]
            )
        for case in section.get("test_cases") or []:
            case_sheet.append(
                [
                    case["code"],
                    case["title"],
                    case.get("preconditions") or "",
                    " / ".join(map(str, case.get("steps") or [])),
                    " / ".join(map(str, case.get("expected") or [])),
                    case.get("category") or "",
                    case.get("priority") or "",
                    case.get("review_status") or "",
                ]
            )
    workbook.save(str(target))
