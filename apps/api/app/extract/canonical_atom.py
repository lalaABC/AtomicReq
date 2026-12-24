"""Atom 数据模型,以及从行为文本生成规范原子。"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.extract.canonical_infer import (
    _acceptance,
    _conditions,
    _estimate,
    _infer_domain,
    _infer_module,
    _infer_terminal_and_role,
    _quality,
)
from app.extract.canonical_lexicon import (
    _BAD_MODULE_LAST,
    _BARE_FIELD,
    _CONDITION_ONLY,
    _FIELD_TAIL,
    _FORMULA_ONLY,
    _GENERIC_OBJECT,
    _PROSE_MARKERS,
    _STATE_ONLY,
    _VAGUE_MARKERS,
    ACTIONS,
    action_of,
)
from app.extract.canonical_split import Clause
from app.extract.classify import classify_text
from app.extract.classify_display import DISPLAY_FORM, DISPLAY_SUBTYPE


@dataclass
class Atom:
    statement: str
    name: str
    module: str
    domain: str
    role: str
    terminal: str
    action: str
    requirement_type: str
    subtype: str
    form: str
    conditions: list[str]
    rules: list[str]
    exclusions: list[str]
    acceptance: list[dict[str, str]]
    estimate: dict[str, int]
    quality: float
    reasons: list[str]
    variants: list[str]
    terminal_inferred: bool
    role_inferred: bool
    module_from_context: bool
    source: str
    evidence_count: int = 1
    sources: Counter[str] = field(default_factory=Counter)
    child_ids: list[str] = field(default_factory=list)
    cluster_id: str = ""
    canonical_key: str = ""

    def signature(self) -> str:
        return "|".join(
            [self.domain, self.action, self.terminal, self.role, _object_key(self.statement)]
        )


def _object_key(statement: str) -> str:
    text = statement
    for _label, pattern in ACTIONS:
        text = pattern.sub("", text)
    text = re.sub(r"用户|管理员|员工|商家|企业|系统|平台|小程序|APP|H5|PC后台|通用", "", text)
    text = re.sub(r"[，,。；;：:、/｜|（）()\[\]【】\s]", "", text)
    return text[:80]


def _base_atom(
    behavior: str,
    clause: Clause,
    row: dict[str, Any],
    context: dict[str, Any],
) -> Atom | None:
    if _invalid_behavior(behavior):
        return None
    source_title = str(row.get("来源文件") or "")
    path = [str(part) for part in context.get("path") or []]
    if not path:
        path = [source_title]
    preliminary_domain = _infer_domain("", behavior, " / ".join(path))
    module, module_from_context = _infer_module(path, source_title, behavior, preliminary_domain)
    domain = _infer_domain(module, behavior, " / ".join(path))
    if _BAD_MODULE_LAST.match(module.split(" / ")[-1]) and len(behavior) <= 16:
        return None
    terminal, role, terminal_inferred, role_inferred = _infer_terminal_and_role(
        row, path, behavior, module
    )
    action = action_of(behavior) or "管理"
    conditions, rules = _conditions(behavior)
    exclusions = _exclusions(behavior)
    statement, name = _statement_and_name(behavior, role, terminal)
    reasons = _atom_reasons(
        behavior,
        module_from_context,
        terminal_inferred,
        role_inferred,
        domain,
        conditions,
        rules,
    )
    quality = _quality(
        statement,
        module,
        module_from_context,
        role,
        terminal,
        role_inferred,
        terminal_inferred,
        domain,
        reasons,
    )
    labels = classify_text(behavior, module_path=module, source_title=source_title)
    if (
        labels.get("content_kind") in {"non_requirement", "taxonomy"}
        and labels.get("confidence", 0) >= 0.85
    ):
        return None
    subtype = DISPLAY_SUBTYPE.get(str(labels.get("requirement_subtype")), "")
    form = DISPLAY_FORM.get(str(labels.get("requirement_form")), "")
    req_type = str(labels.get("req_type") or "functional")
    return Atom(
        statement=statement,
        name=name,
        module=module,
        domain=domain,
        role=role,
        terminal=terminal,
        action=action,
        requirement_type=req_type,
        subtype=subtype,
        form=form,
        conditions=conditions,
        rules=rules or ["前置条件满足后执行"],
        exclusions=exclusions,
        acceptance=_acceptance(action, statement),
        estimate=_estimate(domain, action, statement),
        quality=quality,
        reasons=reasons,
        variants=clause.variants,
        terminal_inferred=terminal_inferred,
        role_inferred=role_inferred,
        module_from_context=module_from_context,
        source=str(context.get("source") or ""),
    )


def _invalid_behavior(behavior: str) -> bool:
    return any(
        (
            _BARE_FIELD.match(behavior),
            _CONDITION_ONLY.match(behavior),
            _FORMULA_ONLY.search(behavior),
            _GENERIC_OBJECT.match(behavior),
            _STATE_ONLY.match(behavior) and len(behavior) <= 8,
            _FIELD_TAIL.search(behavior) and len(behavior) <= 24,
            _PROSE_MARKERS.search(behavior) and not action_of(behavior),
            _VAGUE_MARKERS.search(behavior) and len(behavior) <= 12,
        )
    )


def _exclusions(behavior: str) -> list[str]:
    return [
        part.strip()
        for part in re.split(r"[，,；;。]", behavior)
        if re.search(r"不支持|不包含|不含|除外|禁止|不需要|不做|不考虑|不可", part)
    ]


def _statement_and_name(behavior: str, role: str, terminal: str) -> tuple[str, str]:
    statement = behavior
    if not re.match(r"^(?:用户|管理员|员工|商家|企业|系统|平台)", behavior):
        prefix = "系统" if role == "系统" else role
        if terminal not in {"通用", ""} and role != "系统":
            prefix = f"{role}在{terminal}"
        statement = f"{prefix}{behavior}"
    statement = statement[:160]
    name = re.sub(
        r"^(?:用户可在|用户在|管理员在|商家在|员工在|用户可|管理员|商家|员工|系统)",
        "",
        statement,
    )
    name = re.sub(r"^(?:小程序|APP|H5|PC后台|PC网站|通用|商家端|PDA|大屏|服务端)", "", name)
    return statement, name.strip(" ，,；;。")[:60] or behavior[:60]


def _atom_reasons(
    behavior: str,
    module_from_context: bool,
    terminal_inferred: bool,
    role_inferred: bool,
    domain: str,
    conditions: list[str],
    rules: list[str],
) -> list[str]:
    reasons = []
    if not module_from_context:
        reasons.append("module_inferred")
    if terminal_inferred:
        reasons.append("terminal_inferred")
    if role_inferred:
        reasons.append("role_inferred")
    if domain == "other":
        reasons.append("domain_other")
    if not conditions and not rules:
        reasons.append("no_explicit_rule")
    if (
        len(
            {
                action_of(part)
                for part in re.split(r"[，,；;。]", behavior)
                if part.strip() and action_of(part)
            }
        )
        > 1
    ):
        reasons.append("multi_action")
    if _VAGUE_MARKERS.search(behavior):
        reasons.append("vague")
    if re.search(r"不允许|只允许|若|如果|当|停用时|不可逆", behavior) and not re.match(
        r"^(?:查看|查询|展示|显示|新增|修改|删除|编辑|提交|设置|配置)", behavior
    ):
        reasons.append("condition_heavy")
    return reasons
