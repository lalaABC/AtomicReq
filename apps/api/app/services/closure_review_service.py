"""项目方案闭环审核读写编排。

- GET 只读当前业务快照并匹配最近报告，绝不调用模型；
- POST 只在人工明确请求时调用 Node 审核入口，返回前重新读取当前快照；
- 结果以 AuditEvent 专用 object_type 留痕，不修改需求、审批或工时。
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request
from app.models import AuditEvent
from app.services import (
    audit_service,
    closure_review_linter,
    closure_review_model,
    closure_review_normalizer,
    project_service,
)
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE
from app.services.closure_review_history import build_review_history, requirement_hashes
from app.services.closure_review_scope import build_scope
from app.services.common import canonical_hash

CLOSURE_REVIEW_ACTION = "reviewed"
# 已知机械硬伤只给模型精简摘要，避免它逐条重述；完整内容由 linter 并入结论。
KNOWN_ISSUE_FIELDS = ("title", "dimension", "severity", "requirement_ids")


def _invoke_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """保留服务模块级入口，便于测试替换；实际实现在 closure_review_model。"""
    return closure_review_model.invoke_agent(payload)


def _validate_result(
    result: dict[str, Any],
    scope: dict[str, Any],
    deterministic_issues: list[dict[str, Any]] | None = None,
    **options: Any,
) -> dict[str, Any]:
    return closure_review_model.validate_result(result, scope, deterministic_issues, **options)


def _active_deterministic_for_prompt(
    issues: list[dict[str, Any]],
    waived_fingerprints: list[str],
    resolved_fingerprints: list[str],
) -> list[dict[str, Any]]:
    """送给模型的已知机械硬伤排除已豁免/已拍板处置的指纹，避免模型看到陈旧提示。"""
    waived = set(waived_fingerprints or [])
    resolved = set(resolved_fingerprints or [])
    active: list[dict[str, Any]] = []
    for issue in issues:
        fp = closure_review_normalizer.issue_fingerprint(
            issue.get("dimension"), issue.get("requirement_ids") or [], issue.get("title")
        )
        if fp in waived:
            continue
        if issue.get("title") != "必答问题尚未确认" and fp in resolved:
            continue
        active.append(issue)
    return active


def _known_issue_brief(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{key: issue[key] for key in KNOWN_ISSUE_FIELDS} for issue in issues]


def _review_events(session: Session, tenant_id: str, project_id: str) -> list[AuditEvent]:
    return list(
        session.exec(
            select(AuditEvent)
            .where(
                AuditEvent.tenant_id == tenant_id,
                AuditEvent.object_type == CLOSURE_REVIEW_OBJECT_TYPE,
                AuditEvent.object_id == project_id,
                AuditEvent.action == CLOSURE_REVIEW_ACTION,
            )
            .order_by(col(AuditEvent.at).desc(), col(AuditEvent.id).desc())
        ).all()
    )


def _review_from_event(event: AuditEvent) -> dict[str, Any] | None:
    payload = event.after if isinstance(event.after, dict) else None
    if not payload:
        return None
    scope_hash = payload.get("scope_hash")
    verdict = payload.get("verdict")
    summary = payload.get("summary")
    issues = payload.get("issues")
    if not isinstance(scope_hash, str) or not scope_hash:
        return None
    if verdict not in closure_review_model.VERDICTS:
        return None
    if not isinstance(summary, str) or not summary.strip():
        return None
    if not isinstance(issues, list):
        return None
    reviewed_at = payload.get("reviewed_at")
    if not isinstance(reviewed_at, str) or not reviewed_at:
        reviewed_at = event.at.isoformat() if event.at is not None else ""
    round_value = payload.get("round")
    waived_value = payload.get("waived_count")
    return {
        "scope_hash": scope_hash,
        "verdict": verdict,
        "summary": summary,
        "issues": issues,
        "model": str(payload.get("model") or ""),
        "reviewed_at": reviewed_at,
        "round": round_value if isinstance(round_value, int) else None,
        "waived_count": waived_value if isinstance(waived_value, int) else None,
    }


def _select_review(events: list[AuditEvent], current_hash: str) -> dict[str, Any] | None:
    """优先返回与当前 hash 匹配的最近报告；没有匹配时才回退最新历史。

    这样可避免旧快照的慢请求后到、覆盖新快照已通过的报告显示。
    """
    reviews = [review for event in events if (review := _review_from_event(event)) is not None]
    for review in reviews:
        if review["scope_hash"] == current_hash:
            return review
    return reviews[0] if reviews else None


def get_closure_review(session: Session, actor: Actor, project_id: str) -> dict[str, Any]:
    """GET 只读：绝不触发模型，只比较当前业务 hash 与历次留痕。"""
    scope = build_scope(session, actor, project_id)
    current_hash = canonical_hash(scope)
    review = _select_review(_review_events(session, actor.tenant_id, project_id), current_hash)
    if review is None:
        review_status = "unreviewed"
    elif review["scope_hash"] == current_hash:
        review_status = "current"
    else:
        review_status = "stale"
    return {"status": review_status, "scope_hash": current_hash, "review": review}


def run_closure_review(
    session: Session,
    actor: Actor,
    project_id: str,
    model: str | None = None,
    extra_instruction: str | None = None,
) -> dict[str, Any]:
    """POST：只在人工明确点击时运行模型；调用期间不持项目锁/长事务。"""
    scope = build_scope(session, actor, project_id)
    if not scope["requirements"]:
        raise bad_request(
            "CLOSURE_REVIEW_EMPTY_PROJECT",
            "项目暂无已纳入需求，请先补充方案清单后再发起闭环审核",
        )
    violation = closure_review_model.model_scope_violation(scope)
    if violation:
        raise bad_request(
            "CLOSURE_REVIEW_SCOPE_TOO_LARGE",
            f"当前方案超出单次闭环审核范围：{violation}。请精简或拆分需求后重试",
        )
    deterministic_issues = closure_review_linter.lint_scope(scope)
    scope_hash = canonical_hash(scope)
    # 复审上下文（轮次/上一轮问题/变更需求/生效豁免）在释放事务前读好：
    # 它是送审上下文，不进业务快照、不参与 hash。
    review_history = build_review_history(
        session, actor.tenant_id, project_id, scope["requirements"]
    )
    # 释放读事务，避免模型调用期间占用数据库连接或持有项目行锁。
    session.commit()

    waived_fps = review_history.get("waived_fingerprints") or []
    resolved_fps = review_history.get("resolved_fingerprints") or []
    prompt_known = _active_deterministic_for_prompt(deterministic_issues, waived_fps, resolved_fps)
    extra_note = str(extra_instruction or "").strip()
    invoke_payload: dict[str, Any] = {
        "scope": scope,
        "model": model or "",
        # 机械硬伤已由服务端确定，模型只需专注跨需求业务链路与异常闭环。
        "known_issues": _known_issue_brief(prompt_known),
        "review_history": review_history,
    }
    if extra_note:
        invoke_payload["extra_instruction"] = extra_note
    result = _invoke_agent(invoke_payload)
    review = _validate_result(
        result,
        scope,
        deterministic_issues,
        round_number=int(review_history.get("round") or 1),
        waived_fingerprints=waived_fps,
        resolved_fingerprints=resolved_fps,
    )
    # 模型返回后、写审计前重新确认项目仍然存在且当前用户仍有访问权。
    project_service.require_project_access(session, project_id, actor)

    reviewed_at = datetime.now(UTC).isoformat()
    event = audit_service.record(
        session,
        actor,
        object_type=CLOSURE_REVIEW_OBJECT_TYPE,
        object_id=project_id,
        action=CLOSURE_REVIEW_ACTION,
        after={
            "scope_hash": scope_hash,
            "verdict": review["verdict"],
            "summary": review["summary"],
            "issues": review["issues"],
            "model": review["model"],
            "reviewed_at": reviewed_at,
            # 下一轮复审用它精准对比哪些需求发生了变化。
            "requirement_hashes": requirement_hashes(scope["requirements"]),
            "round": review_history.get("round"),
            "waived_count": len(review.get("waived_issues") or []),
        },
    )
    session.add(event)
    session.commit()

    # 模型返回后重新读取服务端快照；期间被人改动则本次结果只能标 stale。
    final_hash = canonical_hash(build_scope(session, actor, project_id))
    review_payload = {
        "scope_hash": scope_hash,
        "verdict": review["verdict"],
        "summary": review["summary"],
        "issues": review["issues"],
        "model": review["model"],
        "reviewed_at": reviewed_at,
        "round": review_history.get("round"),
        "waived_count": len(review.get("waived_issues") or []),
    }
    return {
        "status": "current" if final_hash == scope_hash else "stale",
        "scope_hash": final_hash,
        "review": review_payload,
    }


__all__ = [
    "CLOSURE_REVIEW_ACTION",
    "CLOSURE_REVIEW_OBJECT_TYPE",
    "build_scope",
    "get_closure_review",
    "run_closure_review",
]
