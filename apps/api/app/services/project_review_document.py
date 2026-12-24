"""评审导出 Word 文档（内部版、客户版、合同附件）。"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from docx import Document
from sqlmodel import Session

from app.core.actor import Actor
from app.core.errors import conflict
from app.models import ProjectReview
from app.prototype import paths
from app.services import audit_service, export_service
from app.services.common import normalize_acceptance
from app.services.customer_scope import customer_scope, private_values, public_text
from app.services.project_review_common import ESTIMATE_ROLES, ROLE_LABELS, _included_items
from app.services.project_review_snapshot import _approved_hours, _selected_approval


def build_internal_word(
    session: Session,
    actor: Actor,
    project_id: str,
    review_id: str,
    version: int | None,
    approved_hash: str | None,
) -> tuple[bytes, ProjectReview]:
    review, snapshot = _selected_approval(
        session, actor, project_id, review_id, version, approved_hash
    )
    document = Document()
    document.add_heading(f"需求方案文档 · R{review.version} 已批准内部版", 0)
    project = snapshot.get("project") or {}
    document.add_paragraph(
        f"项目：{project.get('name') or project_id}　{project.get('code') or ''}"
    )
    document.add_paragraph(
        f"评审：{review.id}\n基线哈希：{review.baseline_hash}\n批准哈希：{review.approved_hash}"
    )
    included = _included_items(snapshot)
    totals, total = _approved_hours(review, snapshot)
    document.add_paragraph(f"纳入 {len(included)} 项　批准总工时：{total:.2f} h")
    document.add_paragraph(_role_hours(totals))
    for item in snapshot["requirements"]:
        document.add_heading(f"{item.get('code') or ''} {item.get('name') or '需求'}", 2)
        if item.get("status") != "included":
            document.add_paragraph("本期不做")
            continue
        document.add_paragraph(f"本期纳入　{(item.get('atom') or {}).get('module_path') or ''}")
        for line in customer_scope(item):
            document.add_paragraph(line)
        document.add_paragraph(_role_hours(item["estimate"]))
        document.add_paragraph(f"小计：{item['estimate_total']:.2f} h")
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue(), review


def _role_hours(estimate: dict) -> str:
    return "五岗位工时：" + "　".join(
        f"{ROLE_LABELS[role]} {estimate[role]:.2f}" for role in ESTIMATE_ROLES
    )


def _customer_hours_table(document, totals, total_hours, count) -> None:
    document.add_paragraph(f"本期交付需求：{count} 项　合计工时：{total_hours:.2f} h")
    table = document.add_table(rows=2, cols=len(ESTIMATE_ROLES) + 1)
    header, amounts = table.rows[0].cells, table.rows[1].cells
    header[0].text, amounts[0].text = "岗位", "合计"
    for index, role in enumerate(ESTIMATE_ROLES, start=1):
        header[index].text = ROLE_LABELS[role]
        amounts[index].text = f"{totals[role]:.2f}"


def _customer_item(document, item, private, hours) -> None:
    item_private = (*private, *private_values(item))
    document.add_heading(public_text(item.get("name"), item_private) or "交付功能", level=2)
    module_path = item.get("custom_module_path") or public_text(
        (item.get("atom") or {}).get("module_path"), item_private
    )
    if module_path:
        document.add_paragraph(f"交付模块：{module_path}")
    terminal = public_text(item.get("terminal"), item_private)
    if terminal:
        document.add_paragraph("交付终端：" + terminal)
    for line in customer_scope(item, private):
        document.add_paragraph(line)
    if hours:
        document.add_paragraph(_role_hours(item["estimate"]))
        document.add_paragraph(f"小计：{item['estimate_total']:.2f} h")
        _customer_acceptance(document, item, item_private)


def _customer_acceptance(document, item, item_private) -> None:
    acceptance = normalize_acceptance(
        item.get("acceptance_overrides") or (item.get("atom_version") or {}).get("acceptance") or []
    )
    public_acceptance = [
        criterion
        for criterion in acceptance
        if public_text(criterion.get("scenario"), item_private)
    ]
    if not public_acceptance:
        return
    document.add_paragraph("验收准则：")
    for criterion in public_acceptance:
        document.add_paragraph(
            f"{criterion['seq']}. {public_text(criterion.get('scenario'), item_private)}　"
            f"前提：{public_text(criterion.get('given'), item_private) or '—'}　"
            f"动作：{public_text(criterion.get('when'), item_private) or '—'}　"
            f"预期：{public_text(criterion.get('then'), item_private) or '—'}"
        )


def _customer_excluded(document, snapshot, private) -> None:
    excluded = [
        item
        for item in snapshot.get("requirements") or []
        if isinstance(item, dict) and item.get("status") != "included"
    ]
    if not excluded:
        return
    document.add_heading("本期不做范围", level=1)
    for item in excluded:
        name = public_text(item.get("name"), (*private, *private_values(item)))
        if name:
            document.add_paragraph(name)


def _customer_document(review: ProjectReview, snapshot: dict, hours: tuple[dict, float] | None):
    if not review.reviewed_at or review.reviewed_by in (None, "", "migration"):
        raise conflict("REVIEW_APPROVAL_EVIDENCE_MISSING", "缺少可核实的批准人或批准时间")
    project = snapshot.get("project") or {}
    private = tuple(
        filter(None, [project.get("id"), project.get("code"), project.get("customer_id")])
    )
    included = _included_items(snapshot)
    document = Document()
    document.add_heading("合同技术附件" if hours else "项目需求方案文档 · 客户确认版", level=0)
    document.add_paragraph(
        f"{public_text(project.get('name'), private) or '项目交付'}　评审版本：R{review.version}"
    )
    if hours:
        totals, total_hours = hours
        _customer_hours_table(document, totals, total_hours, len(included))
    document.add_heading("本期交付范围", level=1)
    for item in included:
        _customer_item(document, item, private, hours)
    _customer_excluded(document, snapshot, private)
    document.add_heading("版本一致性说明", level=1)
    document.add_paragraph(
        "本附件仅来自评审批准时锁定的项目需求快照，不读取批准后对项目需求的修改。"
    )
    return document


def build_customer_word(session, actor, project_id, review_id, version, approved_hash):
    review, snapshot = _selected_approval(
        session, actor, project_id, review_id, version, approved_hash
    )
    stream = BytesIO()
    _customer_document(review, snapshot, None).save(stream)
    return stream.getvalue(), review


def build_contract_attachment(
    session: Session,
    actor: Actor,
    project_id: str,
    review_id: str,
    version: int | None = None,
    approved_hash: str | None = None,
) -> tuple[Path, ProjectReview]:
    review, snapshot = _selected_approval(
        session, actor, project_id, review_id, version, approved_hash
    )
    hours = _approved_hours(review, snapshot)
    document = _customer_document(review, snapshot, hours)
    export_dir = paths.exports_dir(actor.tenant_id, project_id)
    export_dir.mkdir(parents=True, exist_ok=True)
    target = export_service.contract_attachment_target(export_dir, review.version)
    document.save(str(target))
    audit_service.record(
        session,
        actor,
        object_type="project_review",
        object_id=review.id,
        action="contract_exported",
        after={
            "version": review.version,
            "baseline_hash": review.baseline_hash,
            "approved_hash": review.approved_hash,
            "filename": target.name,
            "total_hours": hours[1],
            "requirement_count": len(_included_items(snapshot)),
        },
    )
    session.commit()
    return target, review
