from __future__ import annotations

import re
from typing import Any

from app.extract.classify_labels import _modality, _req_type, _rule_type, _scope
from app.extract.classify_patterns import (
    _ACCEPTANCE_MARKERS,
    _COMPANY_MARKERS,
    _CONDITIONAL,
    _EXCLUSION_MARKERS,
    _PROCESS_ARROW,
    _PROCESS_MARKERS,
    _QUESTIONNAIRE_MARKERS,
    _QUOTE_STRONG,
    _RULE_STRONG,
    _SECTION_MARKERS,
    _SERVICE_MARKERS,
    _TECH_MARKERS,
    _has_verb,
    _is_formula,
    _is_list_like,
    _is_status_list,
    _is_structural,
    _parameter_clues,
    _roles,
    _terminals,
    _verb_count,
    normalize_text,
    split_sentences,
)
from app.extract.classify_result import _result


def _classify_text_impl(
    text: str, *, context: str = "", module_path: str = "", source_title: str = ""
) -> dict[str, Any]:
    normalized = normalize_text(text)
    combined = f"{normalized} {context}".strip()
    if not normalized:
        return _result("unclear", confidence=0.1, needs_review=True, statement=normalized)
    if re.search(r"问卷|调查|测评", source_title):
        return _result(
            "non_requirement",
            action="reject",
            confidence=0.9,
            statement=normalized,
            raw_text=text,
            reason="问卷/调查材料，不是软件需求",
        )

    early = _classify_early(text, normalized, combined)
    if early is not None:
        return early

    process_score = len(_PROCESS_MARKERS.findall(combined))
    rule_score = len(_RULE_STRONG.findall(normalized))
    parameters = _parameter_clues(normalized)
    parameterized = bool(parameters)

    result = _classify_structural(text, normalized)
    if result is not None:
        return result
    result = _classify_process(
        text, normalized, process_score, rule_score, parameters, parameterized, combined
    )
    if result is not None:
        return result
    result = _classify_rule(text, normalized, process_score, rule_score, parameters, parameterized)
    if result is not None:
        return result
    if _is_status_list(normalized) or _is_list_like(normalized):
        return _result(
            "taxonomy",
            action="create_taxonomy",
            confidence=0.75,
            statement=normalized,
            raw_text=text,
            taxonomy_dimension="module",
            taxonomy_value=normalized,
            reason="字段/状态/菜单清单，不是原子",
        )
    if _is_formula(normalized):
        return _result(
            "business_rule",
            action="create_rule",
            confidence=0.8,
            statement=normalized,
            raw_text=text,
            rule_type="calculation",
            parameter_clues=parameters,
            parameterized=parameterized,
            reason="计算公式",
        )
    result = _classify_atom(
        text, normalized, combined, parameters, parameterized, rule_score, process_score
    )
    if result is not None:
        return result
    return _result(
        "unclear",
        confidence=0.35,
        statement=normalized,
        raw_text=text,
        needs_review=True,
        reason="信息不足，无法判断",
    )


def _classify_early(text: str, normalized: str, combined: str) -> dict[str, Any] | None:
    if _QUESTIONNAIRE_MARKERS.search(normalized) and len(normalized) <= 80:
        return _result(
            "non_requirement",
            action="reject",
            confidence=0.85,
            statement=normalized,
            raw_text=text,
            reason="问卷/调查题项",
        )
    if (
        _SECTION_MARKERS.search(normalized)
        or (_TECH_MARKERS.search(normalized) and not _has_verb(normalized))
    ) and len(normalized) <= 100:
        return _result(
            "non_requirement",
            action="reject",
            confidence=0.8,
            statement=normalized,
            raw_text=text,
            reason="技术栈/协议/章节说明，不是业务需求",
        )
    if len(_COMPANY_MARKERS.findall(normalized)) and not _has_verb(normalized):
        return _result(
            "non_requirement",
            action="reject",
            confidence=0.95,
            statement=normalized,
            raw_text=text,
            reason="公司/联系信息",
        )
    rule_score = len(_RULE_STRONG.findall(normalized))
    process_score = len(_PROCESS_MARKERS.findall(combined))
    quote = bool(_QUOTE_STRONG.search(normalized))
    numeric = bool(re.fullmatch(r"[\d\s.,，+\-—/]+", normalized))
    if (
        quote
        and not rule_score
        and not process_score
        and not re.search(r"计算|折扣|运费|结算|优惠|税率|毛利|净利润", normalized)
        and (len(normalized) <= 60 or numeric)
    ):
        return _result(
            "non_requirement",
            action="reject",
            confidence=0.9,
            statement=normalized,
            raw_text=text,
            reason="报价/工时/金额信息",
        )
    service = len(_SERVICE_MARKERS.findall(normalized))
    if (
        service
        and len(normalized) <= 30
        and not _has_verb(normalized)
        and not rule_score
        and not process_score
    ):
        return _result(
            "non_requirement",
            action="reject",
            confidence=0.85,
            statement=normalized,
            raw_text=text,
            reason="设计/测试/部署/培训等服务项",
        )
    return None


def _classify_structural(text: str, normalized: str) -> dict[str, Any] | None:
    if not _is_structural(normalized):
        return None
    dimension = "terminal" if _terminals(normalized) else "role" if _roles(normalized) else "module"
    return _result(
        "taxonomy",
        action="create_taxonomy",
        confidence=0.85,
        statement=normalized,
        raw_text=text,
        taxonomy_dimension=dimension,
        taxonomy_value=normalized,
        reason="纯标题/模块/分类节点",
    )


def _classify_process(
    text: str,
    normalized: str,
    process_score: int,
    rule_score: int,
    parameters: list[dict[str, Any]],
    parameterized: bool,
    combined: str,
) -> dict[str, Any] | None:
    has_arrow = bool(_PROCESS_ARROW.search(combined))
    if not process_score >= 2 and not (
        has_arrow and (process_score >= 1 or normalized.count("→") >= 2)
    ):
        return None
    secondary = ["business_rule"] if rule_score >= 2 else []
    return _result(
        "business_process",
        action="create_process",
        confidence=min(0.9, 0.55 + 0.1 * process_score + (0.1 if has_arrow else 0)),
        statement=normalized,
        raw_text=text,
        secondary=secondary,
        scope=_scope(normalized),
        rule_type=_rule_type(normalized) if secondary else "",
        parameter_clues=parameters,
        parameterized=parameterized,
        needs_review=bool(secondary) or process_score < 3,
        reason="流程/审批/状态流转信号",
    )


def _classify_rule(
    text: str,
    normalized: str,
    process_score: int,
    rule_score: int,
    parameters: list[dict[str, Any]],
    parameterized: bool,
) -> dict[str, Any] | None:
    strong_rule = bool(
        re.search(
            r"由.{0,12}(输入|填写|判定|计算)|仅.{0,12}(扣减|参与|可|直推|间推|收益|可见)|不参与|首单|首次|判定|计算顺序|先.{0,4}算|后.{0,4}(加运费|加价|加收)|运费|折扣",
            normalized,
        )
    )
    if not (
        rule_score >= 2
        or (rule_score >= 1 and (parameterized or _CONDITIONAL.search(normalized) or strong_rule))
    ):
        return None
    scope = _scope(normalized)
    secondary = ["business_process"] if process_score >= 2 else []
    return _result(
        "business_rule",
        action="project_config" if scope in {"project", "customer"} else "create_rule",
        confidence=min(0.9, 0.55 + 0.1 * rule_score + (0.1 if parameterized else 0)),
        statement=normalized,
        raw_text=text,
        rule_type=_rule_type(normalized),
        scope=scope,
        parameter_clues=parameters,
        parameterized=parameterized,
        secondary=secondary,
        needs_review=bool(secondary) or scope in {"project", "customer"},
        reason="阈值/审批/计算/权限/超时规则",
    )


def _classify_atom(
    text: str,
    normalized: str,
    combined: str,
    parameters: list[dict[str, Any]],
    parameterized: bool,
    rule_score: int,
    process_score: int,
) -> dict[str, Any] | None:
    if not _has_verb(normalized) or len(normalized) < 4:
        return None
    secondary = []
    if rule_score >= 2 and parameterized:
        secondary.append("business_rule")
    if process_score >= 2:
        secondary.append("business_process")
    too_many_actions = _verb_count(normalized) >= 3 and len(normalized) >= 40
    vague = bool(re.search(r"等等|待定|后续|具体再|看情况", normalized))
    needs_review = bool(secondary) or too_many_actions or vague
    reason = "排除项" if _EXCLUSION_MARKERS.search(normalized) else "角色/动作/结果可形成原子"
    if too_many_actions:
        reason = "包含多个动作，建议拆分或复核"
    elif vague:
        reason = "含模糊表述，需复核"
    sentences = split_sentences(normalized)
    return _result(
        "atom",
        action="create_atom",
        confidence=min(
            0.9, 0.65 + (0.05 if _terminals(combined) else 0) - (0.1 if needs_review else 0)
        ),
        statement=normalized,
        raw_text=text,
        req_type=_req_type(normalized, ""),
        modality=_modality(normalized),
        terminals=_terminals(combined),
        roles=_roles(combined),
        rules=[s for s in sentences if _RULE_STRONG.search(s)],
        exclusions=[s for s in sentences if _EXCLUSION_MARKERS.search(s)],
        acceptance_hint=[s for s in sentences if _ACCEPTANCE_MARKERS.search(s)],
        parameter_clues=parameters,
        parameterized=parameterized,
        secondary=secondary,
        needs_review=needs_review,
        reason=reason,
        split_suggestion="建议拆分：句子包含多个可独立验收的动作" if too_many_actions else "",
    )
