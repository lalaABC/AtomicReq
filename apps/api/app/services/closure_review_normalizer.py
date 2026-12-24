"""闭环质检 2.0 的容错归一化引擎：问题指纹、ID 智能映射、豁免过滤与收敛判定。

目标：模型返回里的小格式瑕疵（编码代替 id、severity 同义词、缺少字段）不再让
整份报告 502，逐条容错修复；无法定位的问题只剔除该条，绝不静默放水。

- issue_fingerprint：稳定问题指纹，供「豁免此项」落 waiver 记忆与跨轮对齐；
- resolve_requirement_id：id -> code -> name 三级智能映射；
- normalize_issues：单条兜底裁剪（缺字段补默认值、无效 id 剔除）；
- filter_waived_issues：按指纹过滤已豁免问题；
- normalize_verdict：豁免过滤与收敛护栏后的终判对齐。
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from app.services import guard_rules

# 与 closure_review_model 的枚举保持一致（此处自定义避免与接入方循环导入）。
VERDICTS = frozenset({"closed", "gaps", "insufficient"})
SEVERITIES = frozenset({"blocker", "clarify", "suggestion"})

# 指纹里主题的清洗规则：去标点与空白，避免同一问题换个标点就换指纹。
_TOPIC_STRIP_RE = re.compile(r"[\s，。；：、「」『』（）【】\[\](),.;:!?'\"\-—_/\\]+")

# severity 同义词映射：模型偶尔用 critical/question 等词，能对齐就不整份作废。
_SEVERITY_ALIASES = {
    "critical": "blocker",
    "error": "blocker",
    "high": "blocker",
    "blocker": "blocker",
    "question": "clarify",
    "clarify": "clarify",
    "confirm": "clarify",
    "pending": "clarify",
    "info": "suggestion",
    "minor": "suggestion",
    "low": "suggestion",
    "suggestion": "suggestion",
}

# verdict 同义词映射。
_VERDICT_ALIASES = {
    "closed": "closed",
    "close": "closed",
    "pass": "closed",
    "passed": "closed",
    "ok": "closed",
    "通过": "closed",
    "闭环": "closed",
    "gaps": "gaps",
    "gap": "gaps",
    "fail": "gaps",
    "failed": "gaps",
    "有缺口": "gaps",
    "缺口": "gaps",
    "insufficient": "insufficient",
    "信息不足": "insufficient",
    "信息严重不足": "insufficient",
}

_FINGERPRINT_LENGTH = 12


def _norm(value: Any) -> str:
    return str(value or "").strip().casefold()


def norm_topic(value: Any) -> str:
    return _TOPIC_STRIP_RE.sub("", _norm(value))


def issue_fingerprint(dimension: Any, requirement_ids: list[str], title: Any) -> str:
    """稳定问题指纹：维度 + 排序后的需求集合 + 清洗后主题。"""
    payload = f"{_norm(dimension)}|{','.join(sorted(set(requirement_ids)))}|{norm_topic(title)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:_FINGERPRINT_LENGTH]


def normalize_severity(raw: Any) -> str:
    """severity 容错：同义词映射，认不出按 suggestion 兜底（最轻，绝不虚报阻断）。"""
    value = _norm(raw)
    if value in SEVERITIES:
        return value
    return _SEVERITY_ALIASES.get(value, "suggestion")


def normalize_verdict_word(raw: Any) -> str | None:
    """verdict 容错：同义词映射；完全认不出返回 None（交由上层拒绝）。"""
    value = _norm(raw)
    if value in VERDICTS:
        return value
    for token, mapped in _VERDICT_ALIASES.items():
        if token in value:
            return mapped
    return None


def requirement_lookup(requirements: list[dict[str, Any]]) -> dict[str, str]:
    """构造 id 智能映射表：真实 id、code、name 三个键都指向真实 id。"""
    table: dict[str, str] = {}
    for row in requirements or []:
        if not isinstance(row, dict):
            continue
        real_id = str(row.get("id") or "").strip()
        if not real_id:
            continue
        table.setdefault(real_id, real_id)
        for key in ("code", "name"):
            value = str(row.get(key) or "").strip()
            if value:
                table.setdefault(value.casefold(), real_id)
    return table


def resolve_requirement_id(raw: Any, table: dict[str, str]) -> str | None:
    """单值映射：id -> code -> name；完全无匹配返回 None（剔除该引用）。"""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        raw = str(raw)
    if not isinstance(raw, str):
        return None
    value = raw.strip()
    if not value:
        return None
    return table.get(value) or table.get(value.casefold())


def _clean_issue_text(raw: Any, limit: int) -> str:
    text = str(raw or "").strip()
    return text[:limit]


def normalize_issue(
    raw: Any,
    table: dict[str, str],
    *,
    strict_fields: bool = False,
) -> dict[str, Any] | None:
    """单条问题容错归一化；完全不可用（无标题）返回 None。

    strict_fields=True 时 evidence/suggestion 缺失仍算可用（空串兜底），
    由上层按最终 verdict 决定是否需要补充说明。
    """
    if not isinstance(raw, dict):
        return None
    title = _clean_issue_text(raw.get("title"), 300)
    if not title:
        title = _clean_issue_text(raw.get("summary") or raw.get("name"), 300)
    if not title:
        return None
    dimension = _clean_issue_text(raw.get("dimension"), 120) or "未分类维度"
    severity = normalize_severity(raw.get("severity"))
    requirement_ids: list[str] = []
    raw_ids = raw.get("requirement_ids")
    if isinstance(raw_ids, str):
        raw_ids = [raw_ids]
    for item in raw_ids if isinstance(raw_ids, list) else []:
        resolved = resolve_requirement_id(item, table)
        if resolved and resolved not in requirement_ids:
            requirement_ids.append(resolved)
    evidence = _clean_issue_text(raw.get("evidence"), 2000)
    suggestion = _clean_issue_text(raw.get("suggestion"), 2000)
    if strict_fields and (not evidence or not suggestion):
        return None
    return {
        "title": title,
        "dimension": dimension,
        "severity": severity,
        "requirement_ids": requirement_ids,
        "evidence": evidence or "模型未提供证据原文。",
        "suggestion": suggestion or "请结合需求上下文补充该缺口的处理口径。",
        "suggested_answers": _normalize_suggested_answers(raw.get("suggested_answers")),
        "fingerprint": issue_fingerprint(dimension, requirement_ids, title),
    }


def _normalize_suggested_answers(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, str):
            continue
        text = item.strip()[:140]
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
        if len(result) >= 4:
            break
    return result


def normalize_issues(raw_issues: Any, requirements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """整份问题清单容错归一化：逐条修复，不可用的剔除，绝不因单条瑕疵 502。"""
    if not isinstance(raw_issues, list):
        return []
    table = requirement_lookup(requirements)
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in raw_issues:
        issue = normalize_issue(raw, table)
        if issue is None or issue["fingerprint"] in seen:
            continue
        seen.add(issue["fingerprint"])
        result.append(issue)
    return result


def _closure_issue_problems(issue: Any, label: str) -> list[str]:
    """单条问题是否合规；返回问题清单，空表示通过。"""
    if not isinstance(issue, dict):
        return [f"{label}不是对象"]
    problems: list[str] = []
    title = str(issue.get("title") or issue.get("summary") or issue.get("name") or "").strip()
    dimension = str(issue.get("dimension") or "").strip()
    evidence = str(issue.get("evidence") or "").strip()
    suggestion = str(issue.get("suggestion") or "").strip()
    if not title:
        problems.append(f"{label}缺少标题")
    dimensions = guard_rules.get_list("closureReview.dimensions")
    if dimension not in dimensions:
        problems.append(
            f"{label}的维度「{dimension or '空'}」不在六个维度里：{'、'.join(dimensions)}"
        )
    if not evidence:
        problems.append(f"{label}缺少证据原文")
    if not suggestion:
        problems.append(f"{label}缺少补齐建议")
    low, high = guard_rules.get_range("closureReview.suggestedAnswers")
    answers = [
        str(item).strip()
        for item in issue.get("suggested_answers") or []
        if isinstance(item, str) and item.strip()
    ]
    if not low <= len(answers) <= high:
        problems.append(f"{label}的补齐答案要 {low}~{high} 条，当前 {len(answers)} 条")
    own_words = [
        ("标题", title),
        ("补齐建议", suggestion),
        *((f"第 {i} 项答案", answer) for i, answer in enumerate(answers, 1)),
    ]
    for field, text in own_words:
        hit = guard_rules.find_word(text, "wordlists.jargon")
        if hit:
            problems.append(f"{label}的{field}里有技术黑话「{hit}」，请改成大白话")
    return problems


def review_problems(data: dict[str, Any], *, round_number: int = 1) -> list[str]:
    """模型给的审核结论是否合规；返回问题清单，空表示通过。"""
    problems: list[str] = []
    summary = str(data.get("summary") or "").strip()
    max_summary = guard_rules.get_int("closureReview.summaryMaxChars")
    if not summary:
        problems.append("summary 不能为空")
    elif len(summary) > max_summary:
        problems.append(f"summary 有 {len(summary)} 字，超过上限 {max_summary} 字")
    issues = data.get("issues")
    if not isinstance(issues, list):
        problems.append("issues 必须是数组")
        return problems
    if normalize_verdict_word(data.get("verdict")) == "insufficient" and not issues:
        problems.append("判为信息不足时至少要报 1 条问题，说明缺什么信息")
    first_pass_max = guard_rules.get_int("closureReview.firstPassMaxIssues")
    if round_number <= 1 and len(issues) > first_pass_max:
        problems.append(f"初审最多报 {first_pass_max} 条问题，当前 {len(issues)} 条；同类请合并")
    for index, issue in enumerate(issues, 1):
        problems.extend(_closure_issue_problems(issue, f"第 {index} 条问题"))
    return problems


def filter_waived_issues(
    issues: list[dict[str, Any]],
    waived_fingerprints: set[str] | list[str] | tuple[str, ...],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """按豁免指纹过滤；返回 (保留, 已豁免)。"""
    waived = set(waived_fingerprints or [])
    kept: list[dict[str, Any]] = []
    filtered: list[dict[str, Any]] = []
    for issue in issues:
        if issue.get("fingerprint") in waived:
            filtered.append(issue)
        else:
            kept.append(issue)
    return kept, filtered


def blocking_issues(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [issue for issue in issues if issue.get("severity") in {"blocker", "clarify"}]


def has_open_required_question(scope: dict[str, Any]) -> bool:
    questions = scope.get("confirmation_questions")
    if not isinstance(questions, list):
        return False
    return any(
        isinstance(question, dict) and question.get("required") and question.get("status") == "open"
        for question in questions
    )


def normalize_verdict(
    model_verdict: str,
    kept_issues: list[dict[str, Any]],
    deterministic_issues: list[dict[str, Any]],
    scope: dict[str, Any],
    *,
    round_number: int = 1,
) -> str:
    """豁免过滤与收敛护栏后的终判。

    - 过滤豁免后仍有 blocker/clarify、确定性硬伤或未答必答题 → gaps；
    - 全部清空 → closed（模型判 insufficient 且确有硬伤时保持 insufficient）；
    - 第 3 轮起严格收敛：仅模型侧 clarify 自动降级 suggestion，确定性硬伤不降级。
    """
    strict = round_number >= 3
    if strict:
        # 严格收敛态只放宽「模型新提的」clarify；服务端确定性硬伤（缺端/缺角色/
        # 缺页面/缺验收/未答必答题等）永远阻断，绝不随轮次降级。
        for issue in kept_issues:
            if issue.get("severity") == "clarify":
                issue["severity"] = "suggestion"
    merged = [*deterministic_issues, *kept_issues]
    blocking = blocking_issues(merged)
    if not blocking and not has_open_required_question(scope):
        return "closed"
    if model_verdict == "insufficient":
        # 模型显式判「信息不足」即视为信息严重缺失，保持该判定交人工补料。
        return "insufficient"
    return "gaps"
