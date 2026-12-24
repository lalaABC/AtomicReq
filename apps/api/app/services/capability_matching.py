"""能力模板的搜索匹配与打分：动作/对象/模块/角色/终端/配置六类条件。

从 capability_service 拆出（行数与职责治理）：纯匹配打分，不写库。
"""

from __future__ import annotations

from typing import Any

from app.models import CapabilityTemplate

ACTION_ALIASES = {
    "导出": "export",
    "下载": "export",
    "导出数据": "export",
    "查看列表": "view_list",
    "列表": "view_list",
    "查看": "view_list",
    "查看详情": "view_detail",
    "详情": "view_detail",
    "修改": "edit",
    "编辑": "edit",
    "编辑记录": "edit",
    "变更状态": "change_status",
    "状态变更": "change_status",
    "上下架": "change_status",
}


def _normalize_action(value: str | None) -> str:
    if not value:
        return ""
    value = value.strip()
    return ACTION_ALIASES.get(value, value)


def _slot_values(schema: dict[str, Any]) -> list[str]:
    values = []
    for key in ("options", "examples", "values"):
        for item in schema.get(key) or []:
            if isinstance(item, dict):
                item = item.get("value") or item.get("label")
            if item is not None:
                values.append(str(item))
    return values


def _compatible(schema: dict[str, Any], value: str | None) -> bool:
    if not value:
        return True
    values = _slot_values(schema)
    return not values or value in values


def _object_match(template: CapabilityTemplate, object_value: str | None) -> bool:
    if not object_value:
        return True
    text = f"{template.name} {template.description or ''} {template.module_path}"
    values = _slot_values(template.object_schema)
    return object_value in text or object_value in values or not values


def _config_score(
    template: CapabilityTemplate, config: dict[str, Any]
) -> tuple[bool, list[str], float]:
    schema = template.config_schema or {}
    properties = schema.get("properties") or {}
    required = schema.get("required") or []
    missing = [key for key in required if key not in config]
    unknown = [key for key in config if properties and key not in properties]
    score = 0.0
    if not missing:
        score += 0.1
    if not unknown:
        score += 0.05
    return not missing and not unknown, missing + [f"unknown:{key}" for key in unknown], score


def score_template(
    template: CapabilityTemplate,
    action: str | None,
    object_value: str | None,
    module: str | None,
    role: str | None,
    terminal: str | None,
    config: dict[str, Any],
) -> dict[str, Any] | None:
    if action and template.action_key != action or not _object_match(template, object_value):
        return None
    if (
        module
        and module not in template.module_path
        and not template.module_path.startswith("通用/能力模板")
    ):
        return None
    reasons: list[str] = []
    score = 0.4 if action else 0.0
    if action:
        reasons.append(f"动作匹配 {action}")
    if object_value:
        score += 0.25
        reasons.append(f"对象匹配 {object_value}")
    if module:
        score += 0.1
        reasons.append("模块上下文兼容")
    compatible = _compatible(template.role_schema, role) and _compatible(
        template.terminal_schema, terminal
    )
    if compatible:
        score += 0.1
        if role or terminal:
            reasons.append("角色/终端兼容")
    elif role or terminal:
        reasons.append("角色/终端待确认")
    config_ok, config_notes, config_score = _config_score(template, config)
    score += config_score
    reasons.append("配置字段可满足") if config_ok else reasons.extend(
        f"配置待补: {note}" for note in config_notes
    )
    return {
        "template_id": template.id,
        "code": template.code,
        "name": template.name,
        "action_key": template.action_key,
        "category": template.category,
        "version": template.version,
        "module_path": template.module_path,
        "object_schema": template.object_schema,
        "role_schema": template.role_schema,
        "terminal_schema": template.terminal_schema,
        "config_schema": template.config_schema,
        "default_config": template.default_config,
        "rule_slots": template.rule_slots,
        "process_slots": template.process_slots,
        "intent_patterns": template.intent_patterns,
        "examples": template.examples,
        "score": round(min(1.0, score), 3),
        "reasons": reasons,
        "config_compatible": config_ok,
        "missing_config": config_notes,
    }
