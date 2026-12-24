from __future__ import annotations

from typing import Any

from app.models import AgentAssemblyRun
from app.services import guard_rules


def _normalize_options(raw_options: Any, max_options: int | None = None) -> list[dict[str, Any]]:
    """规范化澄清问题选项列表（上限读后台硬规则，跳过 label/value 为空的项）。"""
    if not isinstance(raw_options, list):
        return []
    limit = (
        max_options if max_options is not None else guard_rules.get_range("requirement.options")[1]
    )
    result: list[dict[str, Any]] = []
    for opt in raw_options:
        if not isinstance(opt, dict):
            continue
        label = str(opt.get("label") or "").strip()
        value = str(opt.get("value") or "").strip()
        if not label or not value:
            continue
        raw_impact = opt.get("impact")
        impact = str(raw_impact).strip() or None if raw_impact is not None else None
        result.append({"label": label, "value": value, "impact": impact})
        if len(result) >= limit:
            break
    return result


def _unpack_question(
    raw: Any, max_options: int | None = None
) -> tuple[str, str | None, list[dict[str, Any]], bool]:
    """兼容旧字符串与新结构化问题字典，解包标准字段。"""
    if isinstance(raw, dict):
        q_text = str(raw.get("question") or "").strip()
        raw_why = raw.get("why")
        q_why = str(raw_why).strip() or None if raw_why is not None else None
        q_options = _normalize_options(raw.get("options"), max_options)
        raw_req = raw.get("required")
        q_required = raw_req if isinstance(raw_req, bool) else True
        return q_text, q_why, q_options, q_required
    return str(raw or "").strip(), None, [], True


def question_text(run: AgentAssemblyRun, index: int) -> str:
    """取第 index 条澄清问题的问题文本（沉淀决策记忆用）。"""
    questions = run.assistant_questions or []
    if not 0 <= index < len(questions):
        return ""
    return _unpack_question(questions[index])[0]


QUESTION_KINDS = ("endpoints", "tech_stack", "number", "table", "fields")


def question_kind(run: AgentAssemblyRun, index: int) -> str:
    """取结构化问题形态；普通问题返回空串。"""
    questions = run.assistant_questions or []
    if not 0 <= index < len(questions):
        return ""
    raw = questions[index]
    if not isinstance(raw, dict):
        return ""
    kind = str(raw.get("kind") or "").strip().lower()
    return kind if kind in QUESTION_KINDS else ""


def _question_extras(raw: Any) -> dict[str, Any]:
    """随题卡下发的受控扩展字段（unit / columns / rows / fields）。"""
    if not isinstance(raw, dict):
        return {}
    extras: dict[str, Any] = {}
    unit = str(raw.get("unit") or "").strip()
    if unit:
        extras["unit"] = unit
    if isinstance(raw.get("columns"), list):
        extras["columns"] = [str(c) for c in raw["columns"]]
    if isinstance(raw.get("rows"), list):
        extras["rows"] = [list(row) for row in raw["rows"] if isinstance(row, list)]
    if isinstance(raw.get("fields"), list):
        extras["fields"] = [dict(f) for f in raw["fields"] if isinstance(f, dict)]
    return extras


def run_questions(run: AgentAssemblyRun) -> list[dict]:
    decisions = run.question_decisions or {}
    max_options = guard_rules.get_range("requirement.options")[1]
    items: list[dict] = []
    for index, raw in enumerate(run.assistant_questions or []):
        decision = decisions.get(str(index), {})
        if not isinstance(decision, dict):
            decision = {}
        q_text, q_why, q_options, q_required = _unpack_question(raw, max_options)
        decided_req = decision.get("required")
        required = decided_req if isinstance(decided_req, bool) else q_required
        item = {
            **decision,
            "run_id": run.id,
            "index": index,
            "question": q_text,
            "why": q_why,
            "options": q_options,
            "required": required,
            "answer": decision.get("answer"),
        }
        kind = question_kind(run, index)
        if kind:
            item["kind"] = kind
        extras = _question_extras(raw)
        if extras:
            item.update(extras)
        items.append(item)
    return items


def evidence_status(questions: object) -> str:
    if not isinstance(questions, list):
        return "missing"
    for question in questions:
        if not (
            isinstance(question, dict)
            and isinstance(question.get("required"), bool)
            and isinstance(question.get("run_id"), str)
            and type(question.get("index")) is int
            and isinstance(question.get("answer"), (str, type(None)))
        ):
            return "unknown"
    return "recorded"


def gate(questions: list[dict]) -> dict:
    if evidence_status(questions) != "recorded":
        return {"unresolved_count": None, "first_unresolved": None}
    unresolved = [
        question
        for question in questions
        if question["required"] and not (question.get("answer") or "").strip()
    ]
    first = unresolved[0] if unresolved else None
    return {
        "unresolved_count": len(unresolved),
        "first_unresolved": {"run_id": first["run_id"], "index": first["index"]} if first else None,
    }
