from __future__ import annotations

from typing import Any

from sqlmodel import Session

from app.services.agent_assembly_intent import _intent_from_text, _missing_slots
from app.services.agent_assembly_proposal import _find_atom_for_candidate, _rule_refs
from app.services.capability_proposals import search_capabilities
from app.services.capability_templates import get_template

DEFAULT_BRIEFS: list[dict[str, str]] = [
    {"text": "导出订单", "expected_template": "CAP-EXPORT-DATA"},
    {"text": "导出客户", "expected_template": "CAP-EXPORT-DATA"},
    {"text": "查看订单列表", "expected_template": "CAP-VIEW-LIST"},
    {"text": "查看客户列表", "expected_template": "CAP-VIEW-LIST"},
    {"text": "查看商品详情", "expected_template": "CAP-VIEW-DETAIL"},
    {"text": "新增商品", "expected_template": "CAP-CREATE-RECORD"},
    {"text": "新增客户", "expected_template": "CAP-CREATE-RECORD"},
    {"text": "修改商品", "expected_template": "CAP-EDIT-RECORD"},
    {"text": "修改客户", "expected_template": "CAP-EDIT-RECORD"},
    {"text": "删除商品", "expected_template": "CAP-DELETE-RECORD"},
    {"text": "删除订单", "expected_template": "CAP-DELETE-RECORD"},
    {"text": "导入客户", "expected_template": "CAP-IMPORT-DATA"},
    {"text": "导入商品", "expected_template": "CAP-IMPORT-DATA"},
    {"text": "审批退款", "expected_template": "CAP-APPROVE"},
    {"text": "审批采购", "expected_template": "CAP-APPROVE"},
    {"text": "通知客户", "expected_template": "CAP-NOTIFY"},
    {"text": "同步库存", "expected_template": "CAP-SYNC"},
    {"text": "支付订单", "expected_template": "CAP-PAY"},
    {"text": "退款订单", "expected_template": "CAP-REFUND"},
    {"text": "订单状态变更", "expected_template": "CAP-CHANGE-STATUS"},
]

PILOT_CONFIG: dict[str, dict[str, Any]] = {
    "CAP-VIEW-LIST": {"columns": ["编号", "名称"]},
    "CAP-CREATE-RECORD": {"fields": ["名称"]},
    "CAP-EDIT-RECORD": {"editable_fields": ["名称"]},
    "CAP-CHANGE-STATUS": {
        "from_states": ["待处理"],
        "to_states": ["已完成"],
    },
    "CAP-SYNC": {"source_system": "ERP", "target_system": "商城"},
}


def evaluate_brief(session: Session, tenant_id: str, brief: dict[str, str]) -> dict[str, Any]:
    text = brief["text"]
    base = {
        "brief_id": brief.get("brief_id"),
        "project": brief.get("project"),
    }
    try:
        intent = _intent_from_text(text)
    except Exception as exc:  # HTTPException from the parser
        return {
            **base,
            "text": text,
            "expected_template": brief.get("expected_template"),
            "recognized": False,
            "error": str(exc),
            "template_code": None,
            "template_ok": False,
            "atom_code": None,
            "atom_ok": False,
            "missing_slots": [],
            "rule_count": 0,
            "process_count": 0,
            "score": 0.0,
        }
    # The pilot represents a complete brief: permission/terminal/role and
    # the minimum action config are supplied. Missing-slot behavior itself is
    # covered by the API tests.
    intent["terminal"] = "PC后台"
    intent["role"] = "管理员"
    intent["permissions"] = ["module:operate"]
    search = search_capabilities(
        session,
        tenant_id,
        module=intent.get("module"),
        action=intent.get("action"),
        object_value=intent.get("object"),
        terminal=intent.get("terminal"),
        role=intent.get("role"),
        config=intent.get("config") or {},
        limit=5,
    )
    selected = search[0] if search else None
    template_code = selected["code"] if selected else None
    atom_code = None
    atom_ok = False
    missing: list[str] = []
    rule_count = 0
    process_count = 0
    if selected is not None:
        template = get_template(session, tenant_id, selected["template_id"])
        intent["config"] = {
            **(intent.get("config") or {}),
            **PILOT_CONFIG.get(template.code, {}),
        }
        config = {**(template.default_config or {}), **(intent.get("config") or {})}
        config["object"] = intent.get("object")
        atom, version, _ = _find_atom_for_candidate(
            session, tenant_id, template, str(intent.get("object") or "")
        )
        atom_code = atom.code if atom else None
        atom_ok = atom is not None and version is not None
        rule_refs, process_refs = _rule_refs(
            session,
            tenant_id,
            template,
            atom.module_id if atom else None,
        )
        missing = _missing_slots(template, intent, config, rule_refs)
        if atom is None:
            missing.append("atom_instance")
        rule_count = len(rule_refs)
        process_count = len(process_refs)
    return {
        **base,
        "text": text,
        "expected_template": brief.get("expected_template"),
        "recognized": True,
        "action": intent.get("action"),
        "object": intent.get("object"),
        "template_code": template_code,
        # 真实 brief 没有规则口径的 expected_template 时，正确性留给人工标注。
        "template_ok": (
            template_code == brief["expected_template"] if brief.get("expected_template") else None
        ),
        "atom_code": atom_code,
        "atom_ok": atom_ok,
        "missing_slots": missing,
        "review_required": bool(missing),
        "rule_count": rule_count,
        "process_count": process_count,
        "score": selected["score"] if selected else 0.0,
    }


def run_pilot(
    session: Session, tenant_id: str, briefs: list[dict[str, str]] | None = None
) -> dict[str, Any]:
    rows = briefs or DEFAULT_BRIEFS
    results = [evaluate_brief(session, tenant_id, brief) for brief in rows]
    recognized = [row for row in results if row["recognized"]]
    has_rule_labels = any(brief.get("expected_template") for brief in rows)
    template_matches = [row for row in results if row["template_ok"] is True]
    atom_matches = [row for row in results if row["atom_ok"]]
    review_required = [row for row in results if row.get("review_required")]
    payload: dict[str, Any] = {
        "tenant_id": tenant_id,
        "total": len(results),
        "recognized": len(recognized),
        "recognition_rate": round(len(recognized) / len(results), 4) if results else 0,
        "atom_matched": len(atom_matches),
        "atom_coverage": round(len(atom_matches) / len(results), 4) if results else 0,
        "review_required": len(review_required),
        "review_required_rate": round(len(review_required) / len(results), 4) if results else 0,
        "avg_rule_count": round(sum(row.get("rule_count", 0) for row in results) / len(results), 2)
        if results
        else 0,
        "avg_process_count": round(
            sum(row.get("process_count", 0) for row in results) / len(results), 2
        )
        if results
        else 0,
        "items": results,
        "annotation_mode": has_rule_labels,
        "requires_annotation": not has_rule_labels,
    }
    if has_rule_labels:
        payload["template_matched"] = len(template_matches)
        payload["template_accuracy"] = (
            round(len(template_matches) / len(results), 4) if results else 0
        )
        payload["note"] = "规则基线（built-in expected_template），非人工标注准确率。"
    else:
        payload["template_matched"] = None
        payload["template_accuracy"] = None
        payload["note"] = (
            "真实项目 brief：模板/原子正确性与审核准确率需人工标注后由 "
            "`pilot score` 统计（工作簿见 `pilot workbook` 输出）。"
        )
    return payload


WORKBOOK_HEADERS = [
    "brief_id",
    "项目",
    "简报文本",
    "识别动作",
    "识别对象",
    "匹配模板",
    "匹配原子",
    "待补项",
    "建议决策",
    "人工决策",
    "人工修改说明",
    "是否准确",
]


def suggest_decision(row: dict[str, Any]) -> str:
    if not row.get("recognized") or not row.get("template_code"):
        return "拒绝"
    if row.get("review_required") or not row.get("atom_ok"):
        return "补充"
    return "通过"


def build_workbook(report: dict[str, Any]) -> list[dict[str, str]]:
    rows = []
    for item in report["items"]:
        rows.append(
            {
                "brief_id": str(item.get("brief_id") or ""),
                "项目": item.get("project") or "",
                "简报文本": item.get("text") or "",
                "识别动作": item.get("action") or "",
                "识别对象": item.get("object") or "",
                "匹配模板": item.get("template_code") or "",
                "匹配原子": item.get("atom_code") or "",
                "待补项": "、".join(item.get("missing_slots") or []),
                "建议决策": suggest_decision(item),
                "人工决策": "",
                "人工修改说明": "",
                "是否准确": "",
            }
        )
    return rows


def score_annotations(report: dict[str, Any], annotations: list[dict[str, str]]) -> dict[str, Any]:
    """Phase 6 验收指标：把人工标注合并回跑批结果并统计。

    标注列约定：人工决策 ∈ {通过, 拒绝, 修改}；是否准确 ∈ {1, 0}（空=未标注）。
    审核通过候选准确率 = 人工「通过」且「是否准确=1」的条数 / 人工「通过」总数。
    """
    by_id = {str(row.get("brief_id")): row for row in report["items"]}
    decisions: list[str] = []
    accurate_flags: list[bool] = []
    edits = 0
    for row in annotations:
        brief_id = str(row.get("brief_id") or "").strip()
        item = by_id.get(brief_id)
        if item is None:
            continue
        decision = (row.get("人工决策") or "").strip()
        accurate = (row.get("是否准确") or "").strip()
        item["human_decision"] = decision or None
        item["human_note"] = (row.get("人工修改说明") or "").strip() or None
        if decision in {"通过", "拒绝", "修改"}:
            decisions.append(decision)
        if accurate in {"1", "0"}:
            accurate_flags.append(accurate == "1")
        if decision == "修改":
            edits += 1
    annotated = len(decisions)
    approved = decisions.count("通过")
    approved_accurate = sum(
        1
        for row in annotations
        if (row.get("人工决策") or "").strip() == "通过"
        and (row.get("是否准确") or "").strip() == "1"
    )
    template_accurate = sum(
        1
        for row in annotations
        if (row.get("人工决策") or "").strip() in {"通过", "修改"}
        and (row.get("是否准确") or "").strip() == "1"
    )
    total = len(report["items"])
    review_required_count = sum(1 for item in report["items"] if item.get("review_required"))
    return {
        "total_briefs": total,
        "annotated": annotated,
        "annotation_rate": round(annotated / total, 4) if total else 0,
        "approved": approved,
        "approved_accurate": approved_accurate,
        # 审核通过候选准确率（Phase 6 验收线 ≥85%）
        "approval_accuracy": (round(approved_accurate / approved, 4) if approved else None),
        # 模板/原子匹配准确率（人工口径）
        "template_atom_accuracy": (round(template_accurate / annotated, 4) if annotated else None),
        # 人工修改率 = 修改数 / 已标注
        "modification_rate": round(edits / annotated, 4) if annotated else None,
        # 未绑定/歧义率 = review_required / 总数
        "ambiguous_rate": (round(review_required_count / total, 4) if total else 0),
        "accurate_flags": sum(accurate_flags),
        "verdict": (
            "PASS (≥85%)" if approved and approved_accurate / approved >= 0.85 else "NOT_YET"
        ),
        "note": (
            "未标注的行不参与准确率计算；先把「人工决策/是否准确」两列填完再打分。"
            "审核通过候选准确率的分子分母都只统计人工标注的行。"
        ),
    }
