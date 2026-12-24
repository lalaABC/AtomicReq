"""模型回复解析与本轮 AgentAssemblyRun 构造。

从 ai_requirement_chat_run 拆出（单文件行数治理）：字段取值与原先
create_chat_run 内联逻辑逐一等价。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.core.actor import Actor
from app.models import AgentAssemblyRun
from app.schemas.capability import AssemblyChatRequest
from app.services import guard_rules


@dataclass
class ParsedReply:
    """Pi 会话回复中 create_chat_run 关心的字段（均已按新口径裁剪）。"""

    phase: str
    intents: list[dict[str, Any]]
    system_features: list[dict[str, Any]]
    matched_solution_codes: list[str]
    matched_module_codes: list[str]
    reply: str
    questions: list[dict[str, Any]]
    proposed_flows: list[dict[str, Any]]
    model: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    # AI 识别到的新业务边界 / 明确不做项，落库一律 pending，人工确认后才生效。
    memory_proposals: list[dict[str, Any]] = field(default_factory=list)


_TOOL_LABELS: dict[str, str] = {
    "search_standard_assets": "检索标准资产库",
    "get_asset_detail": "读取资产详情",
    "get_atom_dependencies": "核查功能依赖",
    "inspect_project_scope": "检查项目已有范围",
    "read_project_memories": "查阅项目记忆",
}


def describe_tool_call(name: str, args: dict[str, Any]) -> tuple[str, str]:
    """把需求装配只读工具名与参数翻译成给商务看的中文步骤标签。"""
    label = _TOOL_LABELS.get(name, name or "工具调用")
    if name == "search_standard_assets":
        target = str(args.get("query") or args.get("tier") or "全部资产").strip()
    elif name == "get_asset_detail":
        target = str(args.get("code") or args.get("tier") or "").strip()
    elif name == "get_atom_dependencies":
        codes = args.get("atom_codes")
        target = "、".join(str(c) for c in codes[:3]) if isinstance(codes, list) else ""
    elif name == "inspect_project_scope":
        target = str(args.get("query") or args.get("module_filter") or "当前方案").strip()
    elif name == "read_project_memories":
        raw_categories = args.get("categories")
        if isinstance(raw_categories, list) and raw_categories:
            category_target = "、".join(str(item) for item in raw_categories[:3])
        else:
            category_target = ""
        target = str(args.get("query") or category_target or "全部记忆").strip()
    else:
        target = ""
    return label, target[:60]


def classify_node_model_error(raw: Any, fallback: str = "模型调用失败") -> str:
    """把 Node 原始错误归类成安全中文提示，避免吞掉余额不足/凭据无效等可操作原因。"""
    lower = str(raw or "").strip().lower()
    if any(k in lower for k in ("402", "insufficient_balance", "insufficient balance", "余额不足")):
        return "模型账户余额不足，请充值或在 Agent 配置中更换模型"
    if any(k in lower for k in ("401", "unauthorized", "invalid api key", "no api key")):
        return "模型凭据无效或不可用，请检查 Agent 配置"
    if any(k in lower for k in ("429", "rate limit", "too many requests")):
        return "模型服务限流，请稍后重试"
    return fallback


def _normalize_option(raw: Any) -> dict[str, Any] | None:
    """规范化澄清问题选项，过滤无效或空选项。"""
    if not isinstance(raw, dict):
        return None
    label = str(raw.get("label") or "").strip()
    value = str(raw.get("value") or "").strip()
    if not label or not value:
        return None
    raw_impact = raw.get("impact")
    impact = str(raw_impact).strip() or None if raw_impact is not None else None
    return {"label": label, "value": value, "impact": impact}


EXTRA_QUESTION_KINDS = (
    "multi",
    "endpoints",
    "tech_stack",
    "confirm",
    "number",
    "text",
    "fields",
    "table",
)


def _normalize_question_options(raw_options: Any, max_options: int) -> list[dict[str, Any]]:
    """规范化选项列表，跳过 label/value 为空的项。"""
    options: list[dict[str, Any]] = []
    if not isinstance(raw_options, list):
        return options
    for opt in raw_options:
        normalized = _normalize_option(opt)
        if normalized is not None:
            options.append(normalized)
        if len(options) >= max_options:
            break
    return options


def _normalize_question_extras(kind: str, item: dict[str, Any]) -> dict[str, Any]:
    """按 kind 提取受控扩展字段（unit / columns / rows / fields）。"""
    extras: dict[str, Any] = {}
    unit = str(item.get("unit") or "").strip()
    if kind == "number" and unit:
        extras["unit"] = unit[:12]
    if kind == "table" and isinstance(item.get("columns"), list):
        columns = [str(c).strip() for c in item["columns"] if str(c).strip()]
        if columns:
            extras["columns"] = columns[:8]
    if kind == "table" and isinstance(item.get("rows"), list):
        rows = [
            [str(cell).strip() for cell in row] for row in item["rows"] if isinstance(row, list)
        ]
        if rows:
            extras["rows"] = rows[:12]
    if kind == "fields" and isinstance(item.get("fields"), list):
        fields = _normalize_fields(item["fields"])
        if fields:
            extras["fields"] = fields
    return extras


def _normalize_fields(raw_fields: list[Any]) -> list[dict[str, str]]:
    fields: list[dict[str, str]] = []
    for row in raw_fields:
        if not isinstance(row, dict):
            continue
        label = str(row.get("label") or "").strip()
        if label:
            fields.append({"label": label, "value": str(row.get("value") or "").strip()})
    return fields[:6]


def _normalize_question(item: Any, max_options: int = 6) -> dict[str, Any] | None:
    """将旧版纯文本或新版结构化澄清问题统一为标准字典。"""
    if isinstance(item, str):
        text = item.strip()
        return {"question": text, "why": None, "options": [], "required": True} if text else None
    if not isinstance(item, dict):
        return None
    text = str(item.get("question") or "").strip()
    if not text:
        return None
    raw_why = item.get("why")
    why = str(raw_why).strip() or None if raw_why is not None else None
    raw_required = item.get("required")
    required = raw_required if isinstance(raw_required, bool) else True
    result: dict[str, Any] = {
        "question": text,
        "why": why,
        "options": _normalize_question_options(item.get("options"), max_options),
        "required": required,
    }
    raw_kind = str(item.get("kind") or "").strip().lower()
    if raw_kind in EXTRA_QUESTION_KINDS:
        result["kind"] = raw_kind
    result.update(_normalize_question_extras(raw_kind, item))
    return result


def parse_model_reply(result: dict[str, Any], payload_model: str) -> ParsedReply:
    data = result.get("data") or {}
    intents = [row for row in (data.get("intents") or []) if isinstance(row, dict)][:10]
    system_features = [row for row in (data.get("system_features") or []) if isinstance(row, dict)][
        :25
    ]
    matched_solution_codes = [
        str(c).strip() for c in (data.get("matched_solution_codes") or []) if str(c).strip()
    ]
    matched_module_codes = [
        str(c).strip() for c in (data.get("matched_module_codes") or []) if str(c).strip()
    ]
    memory_proposals = [
        row for row in (data.get("memory_proposals") or []) if isinstance(row, dict)
    ][:8]
    questions: list[dict[str, Any]] = []
    raw_questions = data.get("questions") or []
    if isinstance(raw_questions, list):
        max_questions = guard_rules.get_range("requirement.questions")[1]
        max_options = guard_rules.get_range("requirement.options")[1]
        for item in raw_questions:
            normalized = _normalize_question(item, max_options)
            if normalized is not None:
                questions.append(normalized)
            if len(questions) >= max_questions:
                break
    raw_phase = str(data.get("phase") or "").strip().lower()
    if raw_phase in ("clarify", "assemble"):
        phase = raw_phase
    elif not (intents or system_features or matched_solution_codes or matched_module_codes) and (
        questions
    ):
        phase = "clarify"
    else:
        phase = "assemble"
    return ParsedReply(
        phase=phase,
        intents=intents,
        system_features=system_features,
        matched_solution_codes=matched_solution_codes,
        matched_module_codes=matched_module_codes,
        reply=str(data.get("reply") or "").strip(),
        questions=questions,
        proposed_flows=[row for row in (data.get("flows") or []) if isinstance(row, dict)][:20],
        model=str(result.get("model") or payload_model or ""),
        tool_calls=[row for row in (result.get("tool_calls") or []) if isinstance(row, dict)][:12],
        memory_proposals=memory_proposals,
    )


def new_run(
    actor: Actor,
    project: Any,
    payload: AssemblyChatRequest,
    parsed: ParsedReply,
    prompt_version: str,
) -> AgentAssemblyRun:
    """构造本轮 AgentAssemblyRun（status="proposing"，提交仍由调用方负责）。"""
    base_intent = (
        dict(parsed.intents[0])
        if parsed.intents
        else {"mode": "clarify" if parsed.phase == "clarify" else "system_assembly"}
    )
    run_intent: dict[str, Any] = {**base_intent, "phase": parsed.phase}
    if parsed.tool_calls:
        run_intent["tool_calls"] = parsed.tool_calls
    return AgentAssemblyRun(
        tenant_id=actor.tenant_id,
        project_id=project.id,
        actor_id=actor.user_id,
        idempotency_key=payload.idempotency_key,
        input_text=payload.message,
        intent=run_intent,
        request_intent={**base_intent, "phase": parsed.phase},
        request_intent_known=False,
        assistant_text=parsed.reply or None,
        assistant_questions=parsed.questions,
        assistant_flows=parsed.proposed_flows,
        model=parsed.model,
        prompt_version=prompt_version,
        status="proposing",
    )
