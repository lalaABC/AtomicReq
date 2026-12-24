from __future__ import annotations

from typing import Any

from app.extract.classify_labels import _atomicity, classify_labels


def _enrich_classification(result: dict[str, Any], module_path: str) -> dict[str, Any]:
    kind = result["content_kind"]
    statement = result.get("statement") or ""
    labels = classify_labels(kind, statement, module_path, result.get("rule_type", ""))
    result.update(labels)
    if kind == "atom":
        result["atomicity"] = _atomicity(kind, statement, bool(result.get("needs_review")))
    elif kind == "business_rule":
        result["requirement_form"] = {
            "approval": "validation",
            "calculation": "calculation",
            "pricing": "calculation",
            "settlement": "calculation",
            "validation": "validation",
            "risk_control": "validation",
            "permission": "permission",
            "notification": "notification",
            "time_limit": "state_change",
            "policy": "behavior",
        }.get(labels["requirement_subtype"], "behavior")
    elif kind == "business_process":
        result["requirement_form"] = (
            "state_change"
            if labels["requirement_subtype"] in {"approval_flow", "state_machine", "scheduled_flow"}
            else "behavior"
        )
    return result


def _result(
    kind: str,
    *,
    action: str | None = None,
    confidence: float = 0.5,
    statement: str = "",
    raw_text: str | None = None,
    reason: str = "",
    rule_type: str = "",
    scope: str = "universal",
    parameterized: bool = False,
    parameter_clues: list[dict[str, Any]] | None = None,
    related_process: str = "",
    related_atom: str = "",
    taxonomy_dimension: str = "",
    taxonomy_value: str = "",
    secondary: list[str] | None = None,
    needs_review: bool = False,
    req_type: str = "unclear",
    modality: str = "unknown",
    terminals: list[str] | None = None,
    roles: list[str] | None = None,
    rules: list[str] | None = None,
    exclusions: list[str] | None = None,
    acceptance_hint: list[str] | None = None,
    split_suggestion: str = "",
) -> dict[str, Any]:
    actions = {
        "atom": "create_atom",
        "business_process": "create_process",
        "business_rule": "create_rule",
        "taxonomy": "create_taxonomy",
        "non_requirement": "reject",
        "unclear": "review",
    }
    return {
        "content_kind": kind,
        "suggested_action": action or actions[kind],
        "rule_type": rule_type,
        "scope": scope,
        "parameterized": parameterized,
        "parameter_clues": parameter_clues or [],
        "related_process": related_process,
        "related_atom": related_atom,
        "taxonomy_dimension": taxonomy_dimension,
        "taxonomy_value": taxonomy_value,
        "secondary_kinds": secondary or [],
        "needs_review": needs_review,
        "confidence": round(max(0.1, min(0.95, confidence)), 3),
        "statement": statement,
        "raw_text": raw_text if raw_text is not None else statement,
        "reason": reason,
        "req_type": req_type,
        "modality": modality,
        "terminals": terminals or [],
        "roles": roles or [],
        "rules": rules or [],
        "exclusions": exclusions or [],
        "acceptance_hint": acceptance_hint or [],
        "split_suggestion": ("建议拆成：" + " + ".join(secondary) if secondary else ""),
    }
