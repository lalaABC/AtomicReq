"""工作台导出。Word 与 Markdown 使用同一份已生成版本，Excel 保持实时清单。"""

from __future__ import annotations

import re
from io import BytesIO
from typing import Any
from urllib.parse import quote

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlmodel import Session

from app.core.actor import Actor
from app.core.errors import conflict
from app.services.doc_template_registry import resolve_template_path
from app.services.docx_template_service import (
    build_template_context,
    render_docx_template,
)
from app.services.project_document import (
    ESTIMATE_ROLES,
    ROLE_LABELS,
    ExportAudience,
    ExportFormat,
    build_export_context,
    preview_project_scope,
)

MEDIA_TYPES: dict[str, str] = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "md": "text/markdown; charset=utf-8",
}

__all__ = ["export_project_scope", "preview_project_scope", "MEDIA_TYPES"]


def _render_docx(
    ctx: dict[str, Any],
    *,
    diagrams: list[dict[str, Any]] | None = None,
    template_id: str | None = None,
) -> bytes:
    tpl_path = resolve_template_path(template_id, "srs")
    return render_docx_template(tpl_path, build_template_context(ctx), diagrams=diagrams)


def _render_markdown(ctx: dict[str, Any]) -> bytes:
    return str(ctx["document"]["copy_text"]).encode("utf-8")


def _style_header(sheet: Any) -> None:
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = header_font


def _add_roles_sheet(wb: Any, ctx: dict[str, Any]) -> None:
    # Sheet 3: 五岗位工时拆分
    bold_font = Font(bold=True)
    ws_roles = wb.create_sheet(title="五岗位工时拆分")
    role_headers = [
        "编号",
        "一级模块",
        "二级功能",
        "功能名称",
        *(f"{ROLE_LABELS[r]} (h)" for r in ESTIMATE_ROLES),
        "小计 (h)",
        "折算人天 (d)",
    ]
    ws_roles.append(role_headers)
    _style_header(ws_roles)
    for item in ctx["included"]:
        estimate = item["estimate"]
        ws_roles.append(
            [
                item["code"],
                item["level1"],
                item["level2"],
                item["name"],
                *(estimate.get(role, 0.0) for role in ESTIMATE_ROLES),
                item["hours"],
                item["days"],
            ]
        )
    totals = ctx["totals"]
    ws_roles.append(
        [
            "合计",
            "",
            "",
            f"共 {len(ctx['included'])} 项",
            *(totals.get(role, 0.0) for role in ESTIMATE_ROLES),
            ctx["total_hours"],
            ctx["total_days"],
        ]
    )
    for cell in ws_roles[ws_roles.max_row]:
        cell.font = bold_font


def _add_questions_sheet(wb: Any, ctx: dict[str, Any]) -> None:
    # Sheet 4: 待确认问题
    ws_q = wb.create_sheet(title="待确认问题")
    ws_q.append(["序号", "类型", "问题内容", "状态", "答复"])
    _style_header(ws_q)
    for idx, question in enumerate(ctx["questions"], start=1):
        ws_q.append(
            [
                idx,
                "必答" if question.get("required", True) else "选答",
                str(question.get("question") or ""),
                "已确认" if question.get("answer") else "待确认",
                str(question.get("answer") or "—"),
            ]
        )


def _render_xlsx(ctx: dict[str, Any]) -> bytes:
    project = ctx["project"]
    audience = ctx["audience"]
    audience_label = ctx["audience_label"]

    wb = Workbook()
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    bold_font = Font(bold=True)

    # Sheet 1: 项目概览
    ws_overview = wb.active
    if ws_overview is None:  # 新建 Workbook 必有默认表，防御性处理
        raise RuntimeError("工作簿缺少默认工作表")
    ws_overview.title = "项目概览"
    ws_overview.append(["字段", "内容"])
    for cell in ws_overview[1]:
        cell.fill = header_fill
        cell.font = header_font
    ws_overview.append(["项目编号", project["code"]])
    ws_overview.append(["项目名称", project["name"]])
    ws_overview.append(["导出版本", audience_label])
    ws_overview.append(["所属行业", project.get("industry") or "未指定"])
    ws_overview.append(["区域", project.get("region") or "未指定"])
    ws_overview.append(["纳入功能项数", len(ctx["included"])])
    ws_overview.append(["总工时 (h)", ctx["total_hours"]])
    ws_overview.append(["折算人天 (d, 1d=8h)", ctx["total_days"]])
    ws_overview.column_dimensions["A"].width = 24
    ws_overview.column_dimensions["B"].width = 48

    # Sheet 2: 分级功能清单
    ws_scope = wb.create_sheet(title="分级功能清单")
    scope_headers = [
        "一级模块",
        "二级功能",
        "三级标准功能编号",
        "三级标准功能名称",
        "终端",
        "优先级",
        "功能说明",
        "验收标准",
        "工时 (h)",
        "折算人天 (d)",
    ]
    ws_scope.append(scope_headers)
    for cell in ws_scope[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for item in ctx["included"]:
        ws_scope.append(
            [
                item["level1"],
                item["level2"],
                item["code"],
                item["name"],
                " / ".join(item["terminals"]) or "未指定",
                item["priority"],
                item["description"] or item["statement"] or "",
                item["acceptance_text"] or "按功能说明验证",
                item["hours"],
                item["days"],
            ]
        )
    ws_scope.append(
        [
            "合计",
            "",
            "",
            f"共 {len(ctx['included'])} 项",
            "",
            "",
            "",
            "",
            ctx["total_hours"],
            ctx["total_days"],
        ]
    )
    for cell in ws_scope[ws_scope.max_row]:
        cell.font = bold_font

    if audience == "internal":
        _add_roles_sheet(wb, ctx)
        _add_questions_sheet(wb, ctx)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_project_scope(
    session: Session,
    actor: Actor,
    project_id: str,
    *,
    fmt: ExportFormat = "docx",
    audience: ExportAudience = "customer",
    diagrams: list[dict[str, Any]] | None = None,
    template_id: str | None = None,
) -> tuple[bytes, str, str]:
    """Build export bytes and return (content_bytes, media_type, content_disposition)."""
    if fmt == "xlsx":
        ctx = build_export_context(session, actor, project_id, audience)
    else:
        preview = preview_project_scope(session, actor, project_id, audience=audience)
        state = preview["generation"]
        if state["status"] != "ready" or not preview["views"]["document"]:
            raise conflict("DOCUMENT_NOT_CURRENT", state["message"] or "请先生成当前版本的需求文档")
        ctx = {**preview, "document": preview["views"]["document"]}
    if fmt == "docx":
        payload = _render_docx(ctx, diagrams=diagrams, template_id=template_id)
    elif fmt == "xlsx":
        payload = _render_xlsx(ctx)
    else:
        payload = _render_markdown(ctx)

    project = ctx["project"]
    audience_label = ctx["audience_label"]
    safe_code = re.sub(r"[^A-Za-z0-9._-]+", "-", str(project["code"])).strip("-") or "project"
    safe_name = re.sub(r"[\\/:*?\"<>|\r\n]+", "_", str(project["name"])).strip("_") or "scope"
    utf8_filename = f"{safe_code}-{safe_name}-{audience_label}.{fmt}"
    ascii_filename = f"{safe_code}-{audience}.{fmt}"
    disposition = (
        f"attachment; filename=\"{ascii_filename}\"; filename*=UTF-8''{quote(utf8_filename)}"
    )
    return payload, MEDIA_TYPES[fmt], disposition
