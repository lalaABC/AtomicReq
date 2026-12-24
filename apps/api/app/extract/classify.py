from __future__ import annotations

import re
from typing import Any

from app.extract.classify_impl import (
    _classify_atom,
    _classify_early,
    _classify_process,
    _classify_rule,
    _classify_structural,
)
from app.extract.classify_patterns import (
    _PROCESS_MARKERS,
    _RULE_STRONG,
    _is_formula,
    _is_list_like,
    _is_status_list,
    _parameter_clues,
    normalize_text,
)
from app.extract.classify_result import _enrich_classification, _result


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


def classify_text(
    text: str, *, context: str = "", module_path: str = "", source_title: str = ""
) -> dict[str, Any]:
    result = _classify_text_impl(
        text,
        context=context,
        module_path=module_path,
        source_title=source_title,
    )
    return _enrich_classification(result, module_path)
