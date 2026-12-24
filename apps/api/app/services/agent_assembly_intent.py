from __future__ import annotations

import re
from typing import Any

from sqlmodel import Session, select

from app.core.errors import bad_request
from app.models import AtomFamily, CapabilityTemplate
from app.services.capability_proposals import ACTION_PATTERNS, OBJECT_TERMS


def _resolve_usage_module(
    session: Session,
    tenant_id: str,
    module: str | None,
    *,
    fallback: str | None,
) -> tuple[str | None, str | None]:
    """Resolve the usage-side module for a reference.

    Governance home (atom.module_id) is who maintains the definition; the
    usage-side module is where the reference lives in the project context.
    When the intent names a module, that wins; otherwise fall back to home.
    Returns (module_id, module_name).
    """
    if module:
        row = session.exec(
            select(AtomFamily).where(
                AtomFamily.tenant_id == tenant_id,
                AtomFamily.kind == "business_module",
                (AtomFamily.path == module)
                | (AtomFamily.name == module)
                | (AtomFamily.code == module.strip().upper()),
            )
        ).first()
        if row is not None:
            return row.id, row.name
    if fallback:
        home = session.get(AtomFamily, fallback)
        if home is not None and home.tenant_id == tenant_id:
            return home.id, home.name
    return fallback, None


def _split_values(raw: str) -> list[str]:
    return [
        part.strip() for part in re.split(r"[、,，/\s]+", raw.replace("和", " ")) if part.strip()
    ]


def _extract_text_slots(text: str) -> tuple[str, dict[str, Any], list[str], list[str]]:
    """Extract explicit fields/columns/permissions and mask them for matching."""
    masked = text
    config: dict[str, Any] = {}
    permissions: list[str] = []
    field_pattern = re.compile(
        r"(?:字段|表单字段|列|列表字段|显示字段)\s*(?:包括|包含|为|是|[:：])\s*(.*?)(?=[，,]\s*权限\s*(?:[:：]|包括|包含|为|是)|[。；;\n]|$)"
    )
    for match in field_pattern.finditer(text):
        label = match.group(0)
        values = _split_values(match.group(1))
        key = (
            "columns" if label.startswith("列") or "列表" in label or "显示" in label else "fields"
        )
        if values:
            config[key] = values
        masked = masked.replace(match.group(0), " " * len(match.group(0)))
    permission_pattern = re.compile(
        r"权限\s*(?:包括|包含|为|是)?\s*[:：]?\s*([A-Za-z0-9_:\-]+(?:[、,，\s]+[A-Za-z0-9_:\-]+)*)"
    )
    for match in permission_pattern.finditer(text):
        permissions.extend(_split_values(match.group(1)))
        masked = masked.replace(match.group(0), " " * len(match.group(0)))
    return masked, config, list(dict.fromkeys(permissions)), []


def _extract_constraints(text: str) -> list[str]:
    clauses = re.split(r"[。；;\n，,]", text)
    keywords = re.compile(
        r"满|不满|至少|最多|不超过|不低于|上限|下限|额度|截单|顺延|每天|凌晨|点|箱|件|%|折|脱敏|来源|自动|特批"
    )
    result: list[str] = []
    for clause in clauses:
        value = clause.strip()
        if not value or len(value) > 80:
            continue
        if re.match(r"^(字段|表单字段|列|列表字段|显示字段|权限)", value):
            continue
        if not re.search(r"\d", value) and not keywords.search(value):
            continue
        if value not in result:
            result.append(value)
    return result[:8]


def _best_action_object(text: str) -> tuple[str, str]:
    actions: list[tuple[int, int, str]] = []
    for action, pattern in ACTION_PATTERNS:
        actions.extend((match.start(), match.end(), action) for match in pattern.finditer(text))
    objects: list[tuple[int, int, str]] = []
    for value in OBJECT_TERMS:
        start = 0
        while True:
            index = text.find(value, start)
            if index < 0:
                break
            objects.append((index, index + len(value), value))
            start = index + len(value)
    if not actions or not objects:
        return "", ""
    best: tuple[float, int, int, str, str] | None = None
    for action_start, action_end, action in actions:
        for object_start, object_end, object_value in objects:
            if object_start >= action_end:
                score = (object_start - action_end) - len(object_value) * 0.1
            else:
                score = (action_start - object_end) * 1.5 + 20
            candidate = (score, action_start, -len(object_value), action, object_value)
            if best is None or candidate < best:
                best = candidate
    assert best is not None
    return best[3], best[4]


def _intent_from_text(text: str) -> dict[str, Any]:
    masked, config, permissions, _ = _extract_text_slots(text)
    action, object_value = _best_action_object(masked)
    if not action or not object_value:
        raise bad_request(
            "INTENT_NOT_RECOGNIZED",
            "无法可靠识别标准动作/对象；已保留原文，请补充业务动作、对象和条件，"
            "或到原子库新建标准原子。",
        )
    config.update({"object": object_value})
    constraints = _extract_constraints(text)
    if constraints:
        config["constraints"] = constraints
    if action == "export":
        config.setdefault("format", "xlsx")
    return {
        "action": action,
        "object": object_value,
        "module": None,
        "terminal": None,
        "role": None,
        "config": config,
        "permissions": permissions,
        "rules": [],
        "text": text,
    }


def _missing_slots(
    template: CapabilityTemplate,
    intent: dict[str, Any],
    config: dict[str, Any],
    rule_refs: list[dict[str, Any]] | None = None,
) -> list[str]:
    missing: list[str] = []
    required = (template.config_schema or {}).get("required") or []
    for key in required:
        if key not in config or config.get(key) in (None, "", []):
            missing.append(f"config:{key}")
    available_rule_types = {str(row.get("rule_type")) for row in (rule_refs or [])}
    for slot in template.rule_slots or []:
        if not isinstance(slot, dict) or not slot.get("required"):
            continue
        rule_type = str(slot.get("rule_type") or "")
        if rule_type == "permission" and not intent.get("permissions"):
            missing.append("permission")
        elif (
            rule_type
            and rule_type != "permission"
            and rule_type not in available_rule_types
            and not intent.get("rules")
        ):
            missing.append(f"rule:{rule_type}")
    if not intent.get("terminal") and (template.terminal_schema or {}).get("required"):
        missing.append("terminal")
    if not intent.get("role") and (template.role_schema or {}).get("required"):
        missing.append("role")
    return list(dict.fromkeys(missing))
