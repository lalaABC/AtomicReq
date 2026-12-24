from __future__ import annotations

from typing import Any

from app.services.common import normalize_acceptance


def _write_docx_section(document, section: dict[str, Any]) -> None:
    requirement = section["requirement"]
    version = section.get("atom_version") or {}
    atom = section.get("atom") or {}
    document.add_heading(section["title"], level=2)
    document.add_paragraph(
        f"原子：{atom.get('code', '—')} v{version.get('semver', '—')}　"
        f"优先级：{requirement.get('priority') or '—'}　"
        f"终端：{requirement.get('terminal') or '—'}"
    )
    document.add_paragraph(version.get("statement") or requirement.get("description") or "")
    rules = version.get("rules") or []
    if rules:
        document.add_paragraph("业务规则：")
        for rule in rules:
            document.add_paragraph(str(rule), style="List Bullet")
    exclusions = list(version.get("exclusions") or []) + list(requirement.get("exclusions") or [])
    if exclusions:
        document.add_paragraph("排除项：")
        for item in exclusions:
            document.add_paragraph(str(item), style="List Bullet")
    _write_docx_acceptance(document, section)
    _write_docx_cases(document, section)


def _write_docx_acceptance(document, section: dict[str, Any]) -> None:
    acceptance = normalize_acceptance(section.get("acceptance"))
    if not acceptance:
        return
    document.add_paragraph("验收准则：")
    table = document.add_table(rows=1, cols=5)
    for index, header in enumerate(["序号", "场景", "前提", "动作", "预期"]):
        table.rows[0].cells[index].text = header
    for item in acceptance:
        row = table.add_row().cells
        row[0].text = str(item["seq"])
        row[1].text = item["scenario"]
        row[2].text = item.get("given") or ""
        row[3].text = item.get("when") or ""
        row[4].text = item.get("then") or ""


def _write_docx_cases(document, section: dict[str, Any]) -> None:
    cases = section.get("test_cases") or []
    if not cases:
        return
    document.add_paragraph("测试用例：")
    table = document.add_table(rows=1, cols=4)
    for index, header in enumerate(["编号", "标题", "步骤", "预期"]):
        table.rows[0].cells[index].text = header
    for case in cases:
        row = table.add_row().cells
        row[0].text = case["code"]
        row[1].text = case["title"]
        row[2].text = " / ".join(map(str, case.get("steps") or []))
        row[3].text = " / ".join(map(str, case.get("expected") or []))
