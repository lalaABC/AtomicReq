"""AI 一句话起草规则 / 流程：把一句自然语言起草成结构化草案。

设计取舍（R3 / R10）：
- 起草是纯函数、零副作用、不落库——只返回可直接 POST 到 /rules、/processes 的草案，
  人工确认后才创建（符合「AI 起草、人确认」的资产成长约束）。
- 采用确定性语义解析，不依赖外部模型/API Key，保证任何环境 100% 返回结构化草案。
  输出会经过 RuleCreate / ProcessCreate 校验，确保草案本身一定能被创建端点接受。
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from app.core.errors import bad_request
from app.schemas.process import ProcessCreate
from app.schemas.rule import RuleCreate

_RULE_TYPES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("approval", ("审批", "审核", "复核", "会签")),
    ("permission", ("权限", "角色", "仅限", "仅管理员", "只有", "禁止")),
    ("calculation", ("计算", "费率", "折扣", "税", "金额", "提成", "积分", "单价", "系数")),
    ("notification", ("通知", "提醒", "推送", "短信")),
    ("sla", ("超时", "时效", "逾期", "内完成", "内处理", "SLA")),
    ("state_transition", ("状态", "流转", "变更为", "置为")),
    (
        "validation",
        (
            "必填",
            "不能为空",
            "不得为空",
            "格式",
            "长度",
            "校验",
            "唯一",
            "不得超过",
            "不能超过",
            "不超过",
        ),
    ),
)
_UNIT_PARAM: dict[str, tuple[str, str]] = {
    "%": ("rate_pct", "百分比"),
    "％": ("rate_pct", "百分比"),
    "元": ("amount", "金额（元）"),
    "万": ("amount_wan", "金额（万元）"),
    "天": ("days", "天数"),
    "小时": ("hours", "小时数"),
    "分钟": ("minutes", "分钟数"),
    "次": ("count", "次数"),
    "个": ("count", "数量"),
    "条": ("count", "条数"),
    "位": ("length", "位数"),
}
_NUMBER_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(%|％|元|万|天|小时|分钟|次|个|条|位)?")

_ROLES = (
    "销售", "客户", "财务", "主管", "经理", "仓管", "采购", "管理员", "运营", "客服",
    "法务", "老板", "总监", "审批人", "员工", "买家", "商家", "项目经理", "产品经理", "开发",
    "测试", "出纳", "会计", "HR", "领导",
)  # fmt: skip
_STEP_SPLIT_RE = re.compile(
    r"[\n；;。]+|(?:→|->|=>|>>)|(?:[，,]\s*)?(?:然后|接着|随后|之后|再由|再|最后|最终|首先|先由|先)"
)
_STEP_PREFIX_RE = re.compile(
    r"^\s*(?:\d+[.、)）]|[（(]\d+[)）]|第[一二三四五六七八九十\d]+步[:：]?)\s*"
)
_STEP_TYPES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("approval", ("审批", "审核", "批准", "复核", "驳回")),
    ("notification", ("通知", "提醒", "推送", "短信", "告知")),
    ("decision", ("是否", "如果", "若", "判断", "满足", "超过", "低于", "分流")),
    ("handoff", ("交接", "移交", "转交", "交付", "转给")),
)
_SLA_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(个工作日|工作日|小时|天|分钟)\s*(?:内|以内)")


def _clean_prompt(prompt: str) -> str:
    text = re.sub(r"\s+", " ", (prompt or "").strip())
    if not text:
        raise bad_request("PROMPT_REQUIRED", "请先用一句话描述要起草的规则/流程")
    return text


def _short_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:4].upper()


def _derive_name(text: str, fallback: str) -> str:
    head = re.split(r"[，,。；;\n]", text, maxsplit=1)[0].strip()
    head = head or text
    return (head[:40] or fallback).strip()


def _derive_scope(text: str) -> str:
    if re.search(r"客户专属|专属|定制|私有|某客户|仅.{0,6}客户", text):
        return "customer"
    if re.search(r"行业|本行业|垂直", text):
        return "industry"
    return "universal"


def _classify(text: str, table: tuple[tuple[str, tuple[str, ...]], ...], default: str) -> str:
    for label, words in table:
        if any(word in text for word in words):
            return label
    return default


def _extract_params(text: str) -> tuple[dict[str, Any], dict[str, Any]]:
    properties: dict[str, Any] = {}
    defaults: dict[str, Any] = {}
    for match in _NUMBER_RE.finditer(text):
        raw, unit = match.group(1), match.group(2)
        if unit is None:
            continue  # bare numbers (codes, ordinals) are not tunable parameters
        key, title = _UNIT_PARAM[unit]
        base, idx = key, 1
        while key in properties:
            idx += 1
            key = f"{base}_{idx}"
        value: float | int = float(raw)
        if value.is_integer():
            value = int(value)
        properties[key] = {
            "type": "number",
            "title": title if idx == 1 else f"{title}{idx}",
            "minimum": 0,
        }
        defaults[key] = value
    schema: dict[str, Any] = {"type": "object", "properties": properties}
    return schema, defaults


def draft_rule(prompt: str) -> dict[str, Any]:
    text = _clean_prompt(prompt)
    rule_type = _classify(text, _RULE_TYPES, "business")
    schema, defaults = _extract_params(text)
    payload = {
        "code": f"RL-{rule_type.upper()}-{_short_hash(text)}",
        "name": _derive_name(text, "新业务规则"),
        "rule_type": rule_type,
        "scope": _derive_scope(text),
        "statement": text,
        "parameter_schema": schema,
        "default_params": defaults,
    }
    validated = RuleCreate(**payload)  # guarantees the draft is directly creatable
    return {
        "code": validated.code,
        "name": validated.name,
        "rule_type": validated.rule_type,
        "scope": validated.scope,
        "statement": validated.statement,
        "parameter_schema": validated.parameter_schema,
        "default_params": validated.default_params,
        "source": "deterministic",
    }


def _split_steps(text: str) -> list[str]:
    parts = [
        _STEP_PREFIX_RE.sub("", part).strip(" ，,、:：") for part in _STEP_SPLIT_RE.split(text)
    ]
    steps = [part for part in parts if part and len(part) >= 2]
    # Collapse consecutive duplicates (e.g. "先...，再..." leaves empty fragments).
    return steps[:30]


def _detect_role(fragment: str) -> str | None:
    best: tuple[int, str] | None = None
    for role in _ROLES:
        pos = fragment.find(role)
        if pos == -1:
            continue
        if best is None or pos < best[0] or (pos == best[0] and len(role) > len(best[1])):
            best = (pos, role)
    return best[1] if best else None


def draft_process(prompt: str) -> dict[str, Any]:
    text = _clean_prompt(prompt)
    fragments = _split_steps(text)
    if not fragments:
        fragments = [text]
    steps: list[dict[str, Any]] = []
    for index, fragment in enumerate(fragments, start=1):
        step_type = _classify(fragment, _STEP_TYPES, "requirement")
        steps.append(
            {
                "seq": index,
                "step_key": f"STEP_{index}",
                "step_type": step_type,
                "role": _detect_role(fragment),
                "condition": fragment if step_type == "decision" else None,
                "inputs": {"description": fragment},
                "outputs": {},
                "optional": False,
                "next_step_key": f"STEP_{index + 1}" if index < len(fragments) else None,
                "reject_branch": "STEP_1" if step_type == "approval" and index > 1 else None,
            }
        )
    sla = _SLA_RE.search(text)
    payload = {
        "code": f"FL-{_short_hash(text)}",
        "name": _derive_name(text, "新业务流程"),
        "scope": _derive_scope(text),
        "description": text,
        "sla_policy": f"{sla.group(1)}{sla.group(2)}内完成" if sla else None,
        "steps": steps,
    }
    validated = ProcessCreate(**payload)
    dumped = validated.model_dump(mode="json")
    return {
        "code": dumped["code"],
        "name": dumped["name"],
        "scope": dumped["scope"],
        "description": dumped["description"],
        "sla_policy": dumped["sla_policy"],
        "steps": dumped["steps"],
        "source": "deterministic",
    }
