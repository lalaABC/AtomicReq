"""项目方案闭环审核：Node 模型调用与输出契约校验。

模型只拿到完整业务快照；超出 Node 单次审核上限时由 `model_scope_violation`
显式拒绝，绝不截断后继续给出 closed。模型输出再校验一次，防止假闭环。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from fastapi import HTTPException, status

from app.prototype import paths
from app.services import ai_concurrency, ai_config_service, guard_rules
from app.services import closure_review_normalizer as normalizer
from app.services.closure_scope_validation import walk_scope

VERDICTS = frozenset({"closed", "gaps", "insufficient"})
SEVERITIES = frozenset({"blocker", "clarify", "suggestion"})
MAX_SUMMARY = 8000
MAX_ISSUE_TITLE = 300
MAX_ISSUE_DIMENSION = 120
MAX_ISSUE_TEXT = 2000
MAX_ISSUES = 50

# 与 apps/agents/closure-review-agent/src/closure-review-cli.js 的输入上限保持一致。
NODE_MAX_REQUIREMENTS = 200
NODE_MAX_SCOPE_CHARS = 60_000
NODE_MAX_OTHER_ITEMS = 100
NODE_MAX_OBJECT_KEYS = 80
NODE_MAX_DEPTH = 6
NODE_STRING_LIMITS = {"id": 200, "name": 500, "title": 500}
NODE_DEFAULT_STRING_LIMIT = 8000


def _model_error(message: str = "模型审核失败，请稍后重试") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail={"code": "CLOSURE_REVIEW_MODEL_FAILED", "message": message},
    )


def _output_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail={
            "code": "CLOSURE_REVIEW_OUTPUT_INVALID",
            "message": "模型返回的审核结果不完整或自相矛盾，请重试",
        },
    )


def _scope_error(
    message: str = "当前方案超出单次闭环审核范围，请精简或拆分需求后重试",
) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail={"code": "CLOSURE_REVIEW_SCOPE_TOO_LARGE", "message": message},
    )


def _is_scope_error(raw: Any) -> bool:
    text = str(raw or "")
    return any(
        marker in text
        for marker in (
            "审核范围过大",
            "超过当前模型上限",
            "scope.requirements 超过单次审核上限",
            "scope.requirements 至少需要",
        )
    )


_SAFE_ERROR_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        ("余额不足", "欠费", "insufficient_balance", "402"),
        "模型账户余额不足，请充值或在 Agent 配置中更换模型",
    ),
    (("凭据", "api key", "unauthorized"), "模型凭据无效或不可用，请检查 Agent 配置"),
    (("限流", "rate limit", "429"), "模型服务限流，请稍后重试"),
    (("无法连接", "econnrefused"), "无法连接模型服务，请检查网络或 Agent 配置"),
    (("截断", "length"), "模型输出被上限截断，请重试"),
    (("未调用", "no tool"), "模型未返回审核结果，请重试"),
    (("超时", "timeout"), "模型响应超时，请稍后重试"),
    (("配置", "config"), "共享 AI 配置不完整，请先在 Agent 配置中完成模型设置"),
    (("中断", "aborted"), "模型运行被中断，请重试"),
)


def _safe_model_message(raw: Any) -> str:
    """只暴露可归类的中文提示，绝不回传 stderr、密钥或原始异常。"""
    text = str(raw or "").lower()
    if "过大" in text or ("超过" in text and "上限" in text):
        return "审核范围数据过大，请缩小到单次可审核的需求范围"
    for markers, message in _SAFE_ERROR_RULES:
        if any(marker in text for marker in markers):
            return message
    return "模型审核失败，请稍后重试"


def model_scope_violation(scope: dict[str, Any]) -> str | None:
    """检查完整快照是否会被 Node 压缩/截断；超限时返回明确原因。"""
    requirements = scope.get("requirements")
    if not isinstance(requirements, list):
        return "scope.requirements 不是数组"
    if len(requirements) > NODE_MAX_REQUIREMENTS:
        return f"已纳入需求 {len(requirements)} 条，超过单次上限 {NODE_MAX_REQUIREMENTS} 条"

    violation = walk_scope(scope, 0, "scope")
    if violation:
        return violation
    encoded = json.dumps(scope, ensure_ascii=False, separators=(",", ":"))
    if len(encoded) > NODE_MAX_SCOPE_CHARS:
        return f"完整快照 {len(encoded)} 字符，超过单次上限 {NODE_MAX_SCOPE_CHARS} 字符"
    return None


def invoke_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """调用共享 AI 集成的 Node 审核入口。模型真正在 Node 会话里运行。"""
    if not (ai_config_service.MODELS_PATH.exists() and ai_config_service.SETTINGS_PATH.exists()):
        raise _model_error("共享 AI 配置不完整，请先在 Agent 配置中完成模型设置")
    node = shutil.which("node")
    if not node:
        raise _model_error("未找到 Node.js，无法启动方案闭环审核")
    cli = paths.AGENT_CODE_DIR / "closure-review-agent" / "src" / "closure-review-cli.js"
    if not cli.exists():
        raise _model_error("方案闭环审核入口不存在")
    try:
        with ai_concurrency.sync_agent_slot():
            proc = subprocess.run(
                [node, str(cli)],
                cwd=paths.AGENT_CODE_DIR,
                env=ai_config_service.agent_env(),
                input=json.dumps(payload, ensure_ascii=False),
                text=True,
                capture_output=True,
                # Node 侧默认 360 秒内部超时（可经 CLOSURE_REVIEW_TIMEOUT_MS 上调）；
                # 这里留足启动与收尾余量，容纳网关推理模型 4~8 分钟的真实延迟。
                timeout=600,
                check=False,
            )
    except subprocess.TimeoutExpired as exc:
        raise _model_error("模型响应超时，请稍后重试") from exc
    except OSError as exc:
        raise _model_error("无法启动方案闭环审核") from exc

    try:
        result = json.loads(proc.stdout.strip())
    except (json.JSONDecodeError, AttributeError, TypeError) as exc:
        # stderr 可能包含 provider 细节；只返回固定安全提示。
        raise _model_error() from exc
    if not isinstance(result, dict):
        raise _model_error()
    if proc.returncode != 0 or result.get("ok") is not True:
        raw_error = result.get("error")
        if _is_scope_error(raw_error):
            raise _scope_error()
        raise _model_error(_safe_model_message(raw_error))
    return result


def _strict_text(raw: Any, limit: int) -> str:
    if not isinstance(raw, str):
        raise _output_error()
    text = raw.strip()
    if not text or len(text) > limit:
        raise _output_error()
    return text


def _allowed_requirement_ids(scope: dict[str, Any]) -> set[str]:
    return {
        str(row.get("id"))
        for row in scope.get("requirements") or []
        if isinstance(row, dict) and row.get("id")
    }


def _normalize_suggested_answers(raw: Any) -> list[str]:
    """清洗并校验闭环审核问题附带的建议答复列表。"""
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


def _blocking_issues(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [issue for issue in issues if issue["severity"] in {"blocker", "clarify"}]


def _has_open_required_question(scope: dict[str, Any]) -> bool:
    return any(
        question.get("required") and question.get("status") == "open"
        for question in scope.get("confirmation_questions") or []
        if isinstance(question, dict)
    )


def _ensure_verdict_consistent(
    verdict: str,
    model_issues: list[dict[str, Any]],
    scope: dict[str, Any],
    deterministic_issues: list[dict[str, Any]],
) -> None:
    """closed 仍拒绝模型自相矛盾；有确定性硬伤时，必答问题交由合并后的终判校正。"""
    if verdict == "closed":
        if _blocking_issues(model_issues):
            raise _output_error()
        if _has_open_required_question(scope) and not deterministic_issues:
            raise _output_error()
        return
    merged = [*deterministic_issues, *model_issues]
    if not merged or not _blocking_issues(merged):
        raise _output_error()


def _issue_key(issue: dict[str, Any]) -> tuple[tuple[str, ...], str, str]:
    return (
        tuple(sorted(issue["requirement_ids"])),
        str(issue["dimension"]).strip().casefold(),
        str(issue["title"]).strip().casefold(),
    )


def merge_issues(
    deterministic: list[dict[str, Any]], model_issues: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """确定性硬伤优先保留；与模型问题按需求集合+维度+标题去重，总量受 MAX_ISSUES 约束。"""
    merged: list[dict[str, Any]] = []
    seen: set[tuple[tuple[str, ...], str, str]] = set()
    for issue in [*deterministic, *model_issues]:
        key = _issue_key(issue)
        if key in seen:
            continue
        seen.add(key)
        merged.append(dict(issue))
        if len(merged) >= MAX_ISSUES:
            break
    return merged


def final_verdict(model_verdict: str, issues: list[dict[str, Any]]) -> str:
    """合并后只要有 blocker/clarify 就绝不能是 closed；insufficient 保持原判。"""
    if not _blocking_issues(issues) or model_verdict == "insufficient":
        return model_verdict
    return "gaps"


def _corrected_summary(model_verdict: str, verdict: str, summary: str) -> str:
    """结论被服务端校正时不能沿用与终判矛盾的总结（closed→gaps 或 gaps→closed）。"""
    if model_verdict == verdict:
        return summary
    if model_verdict == "closed":
        return (
            "系统预检发现方案还有必须补齐的缺口，结论为有缺口（见问题清单），"
            "补齐后再重新发起闭环审核。"
        )
    if verdict == "closed":
        return "已生效豁免或人工拍板决策覆盖了模型报出的缺口，且无其余阻断问题，系统终判为闭环。"
    return summary


def _filter_resolved_decisions(
    issues: list[dict[str, Any]],
    resolved_fingerprints: list[str] | set[str] | tuple[str, ...],
) -> list[dict[str, Any]]:
    """过滤已由人工在质检中按指纹拍板写入的决策记忆；必答未确认问题除外。"""
    resolved = set(resolved_fingerprints or [])
    if not resolved:
        return issues
    return [
        issue
        for issue in issues
        if issue.get("title") == "必答问题尚未确认" or issue.get("fingerprint") not in resolved
    ]


def validate_result(
    result: dict[str, Any],
    scope: dict[str, Any],
    deterministic_issues: list[dict[str, Any]] | None = None,
    *,
    round_number: int = 1,
    waived_fingerprints: list[str] | set[str] | tuple[str, ...] = (),
    resolved_fingerprints: list[str] | set[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    """2.0 契约：逐条容错归一化 + 豁免过滤 + 收敛终判，小瑕疵不再整份 502。

    只有结构性失败（非对象、缺 data、summary 空/超长、issues 失控）才拒绝。
    """
    if not isinstance(result, dict) or result.get("ok") is not True:
        raw_error = result.get("error") if isinstance(result, dict) else ""
        raise _model_error(_safe_model_message(raw_error))
    data = result.get("data")
    if not isinstance(data, dict):
        raise _output_error()
    verdict = normalizer.normalize_verdict_word(data.get("verdict"))
    if verdict is None:
        raise _output_error()
    raw_issues = data.get("issues")
    if not isinstance(raw_issues, list):
        raise _model_error("issues 必须是数组")
    if len(raw_issues) > MAX_ISSUES:
        raise _output_error()
    raw_requirements = scope.get("requirements")
    requirements: list[dict[str, Any]] = (
        [row for row in raw_requirements if isinstance(row, dict)]
        if isinstance(raw_requirements, list)
        else []
    )
    # 先逐条容错归一化，再按清洗后的内容校验硬规则：
    # 空串、重复、非字符串答案属于清洗范围，不该因此整份打回。
    issues = normalizer.normalize_issues(raw_issues, requirements)
    problems = normalizer.review_problems({**data, "issues": issues}, round_number=round_number)
    if problems:
        raise _model_error(guard_rules.problems_to_message(problems))
    summary = _strict_text(data.get("summary"), MAX_SUMMARY)

    # 确定性硬伤统一补指纹与建议答复字段，参与同一套去重与豁免过滤。
    prepared_deterministic = [
        {
            **issue,
            "suggested_answers": issue.get("suggested_answers") or [],
            "fingerprint": normalizer.issue_fingerprint(
                issue.get("dimension"), issue.get("requirement_ids") or [], issue.get("title")
            ),
        }
        for issue in (deterministic_issues or [])
    ]
    merged = merge_issues(prepared_deterministic, issues)
    kept, waived = normalizer.filter_waived_issues(merged, waived_fingerprints)
    kept = _filter_resolved_decisions(kept, resolved_fingerprints)
    deterministic_fps = {issue["fingerprint"] for issue in prepared_deterministic}
    final = normalizer.normalize_verdict(
        verdict,
        [issue for issue in kept if issue.get("fingerprint") not in deterministic_fps],
        [issue for issue in kept if issue.get("fingerprint") in deterministic_fps],
        scope,
        round_number=round_number,
    )
    raw_model = result.get("model")
    if raw_model is not None and not isinstance(raw_model, str):
        raise _output_error()
    return {
        "verdict": final,
        "summary": _corrected_summary(verdict, final, summary),
        "issues": kept,
        "waived_issues": waived,
        "model": raw_model.strip() if isinstance(raw_model, str) else "",
    }
