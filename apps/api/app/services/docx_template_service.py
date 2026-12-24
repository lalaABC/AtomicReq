"""基于 docxtpl 的通用 Word 模板渲染与校验服务。

直接基于用户上传/配置的真实 .docx 母版原位填充占位符，
100% 保留母版原有的封面、字体、表格、目录、页眉页脚与版式。
"""

from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Any

from docx.shared import Mm
from docxtpl import DocxTemplate, InlineImage
from jinja2 import Environment, StrictUndefined, TemplateSyntaxError

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
DEFAULT_SRS_TEMPLATE = TEMPLATES_DIR / "srs_standard_template.docx"

STRENGTH_MAP = {"P0": "必须", "P1": "建议", "P2": "可选"}
_PREFIX_NOISE = (
    "需求描述与业务规则：",
    "异常处理与验收要点：",
    "编写目的：",
    "覆盖的业务范围：",
    "不在本期范围：",
    "文档结构导读：",
)


def strip_label_prefix(text: str) -> str:
    """去掉模型输出开头常带的重复列头前缀，避免与表头/标题重样。"""
    cleaned = text.strip()
    for prefix in _PREFIX_NOISE:
        if cleaned.startswith(prefix):
            return cleaned[len(prefix) :].lstrip("\n ：:")
    return cleaned


def merge_nfr_rows(data: dict[str, Any]) -> list[dict[str, str]]:
    """把四类非功能需求合并成一张整齐总表。"""
    groups = (
        ("性能", data.get("nfr_perf") or []),
        ("可靠性", data.get("nfr_reliability") or []),
        ("安全性", data.get("nfr_security") or []),
        ("其他", data.get("nfr_other") or []),
    )
    rows: list[dict[str, str]] = []
    for category, items in groups:
        for item in items:
            rows.append(
                {
                    "code": str(item.get("code") or ""),
                    "category": category,
                    "name": str(item.get("name") or ""),
                    "strength": str(item.get("strength") or "必须"),
                    "requirement": strip_label_prefix(str(item.get("requirement") or "")),
                    "verify": strip_label_prefix(str(item.get("verify") or "")),
                }
            )
    return rows


TEMPLATE_VARIABLES_DOC: dict[str, str] = {
    "title": "文档主标题",
    "subtitle": "文档副标题",
    "doc_code": "文档编号",
    "doc_version": "文档版本（如 V1.0）",
    "doc_status": "文档状态（如 评审稿 / 交付稿）",
    "doc_classification": "文档密级（如 内部 / 公开）",
    "org_name": "编制单位",
    "doc_date": "编制日期（YYYY年M月D日）",
    "audience": "受众标识（customer / internal）",
    "audience_label": "受众中文名（客户交付版 / 内部评审版）",
    "project": "项目信息（code/name/industry/region）",
    "intro": "引言摘要（purpose/overview/scope/out_of_scope/structure）",
    "features": "功能需求 6 列明细（编号/名称/强度/描述规则/异常验收/关联用例）",
    "nfr_perf": "性能需求列表",
    "nfr_reliability": "可靠性需求列表",
    "nfr_security": "安全性需求列表",
    "nfr_other": "其他非功能需求列表",
    "acceptance_cases": "验收用例列表",
    "traceability": "需求与验收追踪矩阵",
    "tbd_items": "待确认事项列表",
    "total_hours": "纳入功能总工时",
    "total_days": "折算人天（1d=8h）",
    "included_count": "纳入功能项数量",
}


def _find_section_text(document_model: dict[str, Any], section_id: str) -> str:
    for sec in document_model.get("sections") or []:
        if sec.get("id") == section_id:
            parts = [
                str(b.get("text") or "").strip()
                for b in (sec.get("blocks") or [])
                if b.get("type") == "paragraph" and str(b.get("text") or "").strip()
            ]
            if parts:
                return "\n".join(parts)
    return ""


def _extract_tables_by_section(
    document_model: dict[str, Any], section_id: str
) -> list[dict[str, Any]]:
    for sec in document_model.get("sections") or []:
        if sec.get("id") == section_id:
            return [b for b in (sec.get("blocks") or []) if b.get("type") == "table"]
    return []


def _build_features_from_ctx(
    ctx: dict[str, Any], document_model: dict[str, Any]
) -> tuple[
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
]:
    """同时生成 6 列功能需求表、验收用例表与追踪矩阵，优先保留 document 中已编排好的编号。"""
    features: list[dict[str, str]] = []
    acceptance_cases: list[dict[str, str]] = []
    traceability: list[dict[str, str]] = []

    included = list(ctx.get("included") or [])
    scope_tables = _extract_tables_by_section(document_model, "scope")
    doc_rows = [r for t in scope_tables for r in (t.get("rows") or []) if len(r) >= 5]

    ac_counter = 0
    for idx, item in enumerate(included):
        code = str(doc_rows[idx][0]) if idx < len(doc_rows) else f"FR-01-{idx + 1:02d}"
        name = str(doc_rows[idx][1]) if idx < len(doc_rows) else str(item.get("name") or "")
        strength = STRENGTH_MAP.get(str(item.get("priority") or ""), "待确认")
        if idx < len(doc_rows):
            desc_text = str(doc_rows[idx][2]).strip()
            rule_text = str(doc_rows[idx][3]).strip()
            desc_and_rules = "\n".join(p for p in (desc_text, rule_text) if p)
            exc_acc = str(doc_rows[idx][4]).strip()
        else:
            desc_and_rules = str(item.get("description") or item.get("statement") or "").strip()
            exc_acc = str(item.get("acceptance_text") or "").strip() or "待补充"

        ac_ids: list[str] = []
        raw_acc = item.get("acceptance") or []
        if raw_acc:
            for acc in raw_acc:
                ac_counter += 1
                ac_code = f"AC-{ac_counter:02d}"
                ac_ids.append(ac_code)
                acceptance_cases.append(
                    {
                        "code": ac_code,
                        "scenario": str(acc.get("scenario") or name),
                        "expected": str(acc.get("then") or "待确认"),
                        "req_ids": code,
                    }
                )
        else:
            ac_counter += 1
            ac_code = f"AC-{ac_counter:02d}"
            ac_ids.append(ac_code)
            acceptance_cases.append(
                {
                    "code": ac_code,
                    "scenario": name,
                    "expected": exc_acc,
                    "req_ids": code,
                }
            )

        ac_text = "、".join(ac_ids)
        features.append(
            {
                "code": code,
                "name": name,
                "strength": strength,
                "desc_and_rules": desc_and_rules or "待补充",
                "exception_and_acceptance": exc_acc or "待补充",
                "ac_ids": ac_text,
            }
        )
        traceability.append(
            {
                "req_code": code,
                "req_name": name,
                "strength": strength,
                "ac_ids": ac_text,
            }
        )

    # 若 included 为空但文档里有现成表格行，则直接从文档表兜底映射，保证预览/导出不空白
    if not features and doc_rows:
        for idx, row in enumerate(doc_rows, start=1):
            code = str(row[0])
            ac_code = f"AC-{idx:02d}"
            features.append(
                {
                    "code": code,
                    "name": str(row[1]),
                    "strength": "必须",
                    "desc_and_rules": f"{row[2]}\n{row[3]}".strip(),
                    "exception_and_acceptance": str(row[4]),
                    "ac_ids": ac_code,
                }
            )
            acceptance_cases.append(
                {
                    "code": ac_code,
                    "scenario": str(row[1]),
                    "expected": str(row[4]),
                    "req_ids": code,
                }
            )
            traceability.append(
                {"req_code": code, "req_name": str(row[1]), "strength": "必须", "ac_ids": ac_code}
            )

    return features, acceptance_cases, traceability


def _build_tbd_items(ctx: dict[str, Any]) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for idx, q in enumerate(ctx.get("questions") or [], start=1):
        question = str(q.get("question") or "").strip()
        answer = str(q.get("answer") or "").strip()
        if question and not answer:
            items.append(
                {
                    "code": f"TBD-{idx:02d}",
                    "target": "必答" if q.get("required", True) else "选答",
                    "content": question,
                    "owner": "业务方 / 产品经理",
                    "impact": "高" if q.get("required", True) else "中",
                }
            )
    return items


def build_template_context(ctx: dict[str, Any]) -> dict[str, Any]:
    """将导出上下文转换为供各类 Word 模板（SRS / 确认书 / 合同）复用的统一字典。"""
    document_model = ctx.get("document") or {}
    project = ctx.get("project") or {}
    code = str(project.get("code") or "DOC")
    audience = str(ctx.get("audience") or "customer")
    default_label = "内部评审版" if audience == "internal" else "客户交付版"
    audience_label = str(ctx.get("audience_label") or default_label)
    today = date.today()
    included = ctx.get("included") or []

    features, acceptance_cases, traceability = _build_features_from_ctx(ctx, document_model)
    intro_text = _find_section_text(document_model, "intro")
    project_name = str(project.get("name") or document_model.get("title") or "项目")

    return {
        "title": str(document_model.get("title") or project_name),
        "subtitle": str(document_model.get("subtitle") or ""),
        "doc_code": f"{code}-SRS",
        "doc_version": "V1.0",
        "doc_status": "交付稿" if audience == "customer" else "评审稿",
        "doc_classification": "公开" if audience == "customer" else "内部",
        "org_name": str(project.get("org_name") or "AtomicReq"),
        "doc_date": f"{today.year}年{today.month}月{today.day}日",
        "audience": audience,
        "audience_label": audience_label,
        "project": {
            "code": code,
            "name": project_name,
            "industry": str(project.get("industry") or "待确认"),
            "region": str(project.get("region") or "待确认"),
        },
        "intro": {
            "purpose": intro_text
            or (
                f"本文规定{project_name}的业务范围、功能需求、非功能需求与验收标准，"
                "作为设计、开发、测试与验收的共同依据。"
            ),
            "overview": (
                f"{project_name}面向业务与运营团队，围绕核心业务流程实现线上化与标准化管理。"
            ),
            "scope": f"覆盖本次纳入范围的 {len(features)} 项核心功能需求（详见第 4 章）。",
            "out_of_scope": (
                "未在本版本功能清单中列出的定制化需求及外部系统改造项，均不在本期范围内。"
            ),
            "structure": (
                "第 1～3 章明确范围与角色对象；第 4～6 章定义功能、非功能与数据接口需求；"
                "第 7～8 章给出验收标准与追踪管理。"
            ),
        },
        "features": features,
        "nfr_perf": [],
        "nfr_reliability": [],
        "nfr_security": [],
        "nfr_other": [],
        "nfr_all": [],
        "acceptance_cases": acceptance_cases,
        "traceability": traceability,
        "tbd_items": _build_tbd_items(ctx),
        "flow_diagrams": [],
        "total_hours": ctx.get("total_hours", 0),
        "total_days": ctx.get("total_days", 0),
        "included_count": len(included),
    }


def validate_docx_template(raw: bytes) -> dict[str, Any]:
    """校验上传的 .docx 模板 Jinja2 语法并提取所用顶层变量名。"""
    try:
        tpl = DocxTemplate(BytesIO(raw))
        variables = tpl.get_undeclared_template_variables(jinja_env=Environment())
        return {"valid": True, "variables": sorted(variables), "error": ""}
    except TemplateSyntaxError as exc:
        msg = f"模板语法错误（第 {exc.lineno} 行）：{exc.message}"
        return {"valid": False, "variables": [], "error": msg}
    except Exception as exc:
        return {"valid": False, "variables": [], "error": f"模板解析失败：{exc}"}


_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_DIAGRAM_WIDTH_MM = 142


def _build_inline_diagrams(
    tpl: DocxTemplate, diagrams: list[dict[str, Any]] | None
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for idx, item in enumerate(diagrams or [], start=1):
        png_bytes = item.get("png_bytes")
        if not isinstance(png_bytes, bytes) or not png_bytes.startswith(_PNG_MAGIC):
            continue
        title = str(item.get("title") or f"业务流程 {idx}").strip()
        result.append(
            {
                "image": InlineImage(tpl, BytesIO(png_bytes), width=Mm(_DIAGRAM_WIDTH_MM)),
                "caption": f"图1-{idx}　{title}",
            }
        )
    return result


def render_docx_template(
    template_source: Path | bytes,
    context: dict[str, Any],
    *,
    diagrams: list[dict[str, Any]] | None = None,
) -> bytes:
    """使用 docxtpl 将上下文直接渲染进指定的 .docx 母版。"""
    source: Path | BytesIO = (
        BytesIO(template_source) if isinstance(template_source, bytes) else template_source
    )
    tpl = DocxTemplate(source)
    render_ctx = {**context, "flow_diagrams": _build_inline_diagrams(tpl, diagrams)}
    tpl.render(render_ctx, jinja_env=Environment(autoescape=True, undefined=StrictUndefined))
    buf = BytesIO()
    tpl.save(buf)
    return buf.getvalue()
