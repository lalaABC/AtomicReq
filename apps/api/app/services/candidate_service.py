from datetime import datetime
from typing import Any, Literal

from sqlmodel import Session, col, select

from app.core.actor import ROLE_ADMIN, Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import CandidateRequirement
from app.schemas.atom import AtomCreate
from app.schemas.candidate import ReviewAction
from app.services import audit_service, candidate_draft_helpers, project_service
from app.services.atom_write_service import add_atom_draft
from app.services.candidate_visibility import list_visible, require_reviewable, require_visible

type ReviewStatus = Literal["pending", "accepted", "rejected"]

# 候审状态机：只有 pending 能发起新裁决，accepted/rejected 是终态。
REVIEW_TRANSITIONS: dict[str, dict[ReviewAction, ReviewStatus]] = {
    "pending": {"accept": "accepted", "reject": "rejected"},
    "accepted": {},
    "rejected": {},
}

PROMOTION_TYPES = (
    "solution_package",
    "standard_feature",
    "feature_variant",
    "business_rule",
    "business_process",
    "customer_private",
)
DEFAULT_PROMOTION_TYPE = "standard_feature"
DEFAULT_REUSE_FACTOR = 0.32
STANDARD_REUSE_FACTORS = (0.25, 0.32, 0.50)


def normalize_promotion_type(value: str | None, *, strict: bool = False) -> str:
    if value is None or not str(value).strip():
        return DEFAULT_PROMOTION_TYPE
    cleaned = str(value).strip()
    if cleaned in PROMOTION_TYPES:
        return cleaned
    if strict:
        raise bad_request(
            "INVALID_PROMOTION_TYPE",
            f"不支持的入库类型：{cleaned}（允许：{', '.join(PROMOTION_TYPES)}）",
        )
    return DEFAULT_PROMOTION_TYPE


def sum_estimate_hours(estimate: dict[str, Any] | None) -> float:
    if not isinstance(estimate, dict):
        return 0.0
    total = 0.0
    for val in estimate.values():
        try:
            num = float(val)
        except (TypeError, ValueError):
            continue
        if num > 0:
            total += num
    return round(total, 2)


def calculate_promotion_roi(
    original_hours: float,
    reuse_factor: float = DEFAULT_REUSE_FACTOR,
) -> dict[str, float]:
    """Compute promotion ROI metrics for a candidate asset (1 person-day = 8 hours)."""
    try:
        orig = float(original_hours)
    except (TypeError, ValueError) as exc:
        raise bad_request("INVALID_ORIGINAL_HOURS", "原项目工时必须为非负数字") from exc
    if orig < 0:
        raise bad_request("INVALID_ORIGINAL_HOURS", "原项目工时不能为负数")
    try:
        factor = float(reuse_factor)
    except (TypeError, ValueError) as exc:
        raise bad_request(
            "INVALID_REUSE_FACTOR", "复用系数必须为 (0, 1] 之间的数值（常用 0.25 / 0.32 / 0.50）"
        ) from exc
    if factor <= 0 or factor > 1.0:
        raise bad_request(
            "INVALID_REUSE_FACTOR", "复用系数必须在 (0, 1] 范围内（常用 0.25 / 0.32 / 0.50）"
        )
    orig = round(orig, 2)
    factor = round(factor, 4)
    reuse_hours = round(orig * factor, 2)
    saved_hours = round(max(0.0, orig - reuse_hours), 2)
    saved_days = round(saved_hours / 8.0, 2)
    efficiency_pct = round((saved_hours / orig) * 100.0, 1) if orig > 0 else 0.0
    return {
        "original_hours": orig,
        "reuse_factor": factor,
        "reuse_hours": reuse_hours,
        "saved_hours": saved_hours,
        "saved_days": saved_days,
        "efficiency_pct": efficiency_pct,
    }


def _lock_for_review(session: Session, actor: Actor, candidate_id: str) -> CandidateRequirement:
    """锁定候审行，保证并发裁决只有一个赢家。"""
    row = session.exec(
        select(CandidateRequirement)
        .where(
            CandidateRequirement.id == candidate_id,
            CandidateRequirement.tenant_id == actor.tenant_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    if row is None:
        raise not_found("candidate_requirement", candidate_id)
    require_reviewable(session, actor, row)
    return row


def next_review_status(state: str, action: ReviewAction) -> ReviewStatus:
    """按状态机推导裁决后的状态；终态重复裁决返回 409 与恢复动作。"""
    if state == "rejected" and action == "reject":
        return "rejected"
    transitions = REVIEW_TRANSITIONS.get(state, {})
    if action not in transitions:
        code, message = {
            "accepted": ("CANDIDATE_ALREADY_ACCEPTED", "Candidate already accepted"),
            "rejected": ("CANDIDATE_ALREADY_REJECTED", "该候选已驳回"),
        }.get(state, ("CANDIDATE_REVIEW_UNAVAILABLE", "该候选的当前状态不支持复核"))
        raise conflict(
            code,
            message,
            details={
                "review_status": state,
                "available_actions": list(transitions),
                "next_action": "refresh_candidates",
            },
        )
    return transitions[action]


def get_candidate(session: Session, actor: Actor, candidate_id: str) -> CandidateRequirement:
    """单条读取同样收敛到项目可见范围，不能只按租户过滤。"""
    candidate = session.get(CandidateRequirement, candidate_id)
    if candidate is None or candidate.tenant_id != actor.tenant_id:
        raise not_found("candidate_requirement", candidate_id)
    require_visible(session, actor, candidate)
    return candidate


def _update_draft_fields(
    candidate: CandidateRequirement,
    draft: dict[str, Any],
    values: dict[str, Any],
) -> None:
    for key, value in values.items():
        if value is None:
            continue
        draft[key] = value
        if key in {"module_path", "statement"}:
            setattr(candidate, key, value)


def _resolve_roi(
    draft: dict[str, Any],
    original_hours: float | None,
    reuse_factor: float | None,
    estimate: dict[str, float] | None,
) -> dict[str, float]:
    existing = draft["roi"] if isinstance(draft.get("roi"), dict) else {}
    resolved_hours = (
        original_hours
        if original_hours is not None
        else sum_estimate_hours(estimate)
        if estimate is not None
        else float(existing["original_hours"])
        if existing.get("original_hours") is not None
        else sum_estimate_hours(draft.get("estimate"))
    )
    resolved_factor = (
        reuse_factor
        if reuse_factor is not None
        else float(existing["reuse_factor"])
        if existing.get("reuse_factor") is not None
        else DEFAULT_REUSE_FACTOR
    )
    return calculate_promotion_roi(resolved_hours, resolved_factor)


def update_candidate_draft(
    session: Session,
    actor: Actor,
    candidate_id: str,
    *,
    promotion_type: str | None = None,
    reuse_factor: float | None = None,
    original_hours: float | None = None,
    estimate: dict[str, float] | None = None,
    code: str | None = None,
    name: str | None = None,
    module_path: str | None = None,
    domain: str | None = None,
    statement: str | None = None,
    acceptance: list[dict] | None = None,
) -> CandidateRequirement:
    candidate = get_candidate(session, actor, candidate_id)
    if candidate.review_status != "pending":
        raise conflict("CANDIDATE_NOT_PENDING", "仅待审核状态的候选项允许修改草案与 ROI")

    draft = dict(candidate.draft or {})
    if promotion_type is not None:
        draft["promotion_type"] = normalize_promotion_type(promotion_type, strict=True)
    else:
        draft["promotion_type"] = normalize_promotion_type(
            draft.get("promotion_type"), strict=False
        )

    _update_draft_fields(
        candidate,
        draft,
        {
            "code": code,
            "name": name,
            "module_path": module_path,
            "domain": domain,
            "statement": statement,
            "acceptance": acceptance,
            "estimate": estimate,
        },
    )
    draft["roi"] = _resolve_roi(draft, original_hours, reuse_factor, estimate)
    candidate.draft = draft
    session.add(candidate)
    audit_service.record(
        session,
        actor,
        object_type="candidate_requirement",
        object_id=candidate.id,
        action="draft_updated",
        after={"promotion_type": draft["promotion_type"], "roi": draft["roi"]},
    )
    session.commit()
    session.refresh(candidate)
    return candidate


def apply_tweak_instruction(
    text: str,
    draft: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """把自然语言微调指令落到草案副本上并重算 ROI。"""
    return candidate_draft_helpers.apply_tweak(
        text,
        draft,
        DEFAULT_REUSE_FACTOR,
        sum_estimate_hours,
        normalize_promotion_type,
        calculate_promotion_roi,
    )


def ai_tweak_candidate(
    session: Session,
    actor: Actor,
    candidate_id: str,
    instruction: str,
) -> CandidateRequirement:
    """按自然语言指令就地微调待审草案（复用率 / 工时 / 改名 / 删条）并重算 ROI。"""
    candidate = get_candidate(session, actor, candidate_id)
    if candidate.review_status != "pending":
        raise conflict("CANDIDATE_NOT_PENDING", "仅待审核状态的候选项允许微调")
    text = (instruction or "").strip()
    if not text:
        raise bad_request("INSTRUCTION_REQUIRED", "微调指令不能为空")

    draft, applied = apply_tweak_instruction(text, dict(candidate.draft or {}))
    candidate.draft = draft
    session.add(candidate)
    audit_service.record(
        session,
        actor,
        object_type="candidate_requirement",
        object_id=candidate.id,
        action="ai_tweaked",
        after={"instruction": text, "applied": applied, "roi": draft["roi"]},
    )
    session.commit()
    session.refresh(candidate)
    return candidate


def list_candidates(
    session: Session,
    *,
    actor: Actor,
    review_status: str | None = "pending",
    project_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[CandidateRequirement]]:
    statement = select(CandidateRequirement).where(
        CandidateRequirement.tenant_id == actor.tenant_id
    )
    if project_id:
        project_service.require_project_access(session, project_id, actor)
        statement = statement.where(CandidateRequirement.project_id == project_id)
    if actor.role != ROLE_ADMIN:
        statement = statement.where(list_visible(actor))
    if review_status:
        statement = statement.where(CandidateRequirement.review_status == review_status)
    rows = list(session.exec(statement.order_by(col(CandidateRequirement.created_at).desc())).all())
    return len(rows), rows[offset : offset + limit]


def accept_candidate(
    session: Session,
    actor: Actor,
    candidate_id: str,
    *,
    code: str,
    name: str,
    module_path: str = "未分类",
    domain: str | None = None,
    statement: str | None = None,
    estimate: dict | None = None,
    acceptance: list | None = None,
) -> CandidateRequirement:
    candidate = _lock_for_review(session, actor, candidate_id)
    next_status = next_review_status(candidate.review_status, "accept")

    atom_kwargs = candidate_draft_helpers.build_promoted_atom_create(
        candidate,
        code=code,
        name=name,
        module_path=module_path,
        domain=domain,
        statement=statement,
        estimate=estimate,
        acceptance=acceptance,
    )
    atom = add_atom_draft(session, actor, AtomCreate(**atom_kwargs))
    candidate.review_status = next_status
    candidate.matched_atom_id = atom.id
    session.add(candidate)
    audit_service.record(
        session,
        actor,
        object_type="candidate_requirement",
        object_id=candidate.id,
        action="accepted",
        after={"atom_id": atom.id, "code": code},
    )
    session.commit()
    session.refresh(candidate)
    return candidate


def reject_candidate(session: Session, actor: Actor, candidate_id: str, note: str | None = None):
    candidate = _lock_for_review(session, actor, candidate_id)
    next_status = next_review_status(candidate.review_status, "reject")
    if next_status == candidate.review_status:
        # 重复驳回是幂等操作：不改状态、不重复留痕。
        return candidate
    candidate.review_status = next_status
    candidate.review_note = note
    session.add(candidate)
    audit_service.record(
        session,
        actor,
        object_type="candidate_requirement",
        object_id=candidate.id,
        action="rejected",
        reason=note,
    )
    session.commit()
    session.refresh(candidate)
    return candidate


def candidate_dict(candidate: CandidateRequirement) -> dict:
    created: datetime = candidate.created_at
    draft = dict(candidate.draft or {})
    promotion_type = normalize_promotion_type(draft.get("promotion_type"), strict=False)
    roi = draft.get("roi") if isinstance(draft.get("roi"), dict) else None
    if roi is None and isinstance(draft.get("estimate"), dict) and draft.get("estimate"):
        roi = calculate_promotion_roi(sum_estimate_hours(draft.get("estimate")))
    return {
        "id": candidate.id,
        "project_id": candidate.project_id,
        "raw_text": candidate.raw_text,
        "statement": candidate.statement,
        "module_path": candidate.module_path,
        "review_status": candidate.review_status,
        "available_actions": list(REVIEW_TRANSITIONS.get(candidate.review_status, {})),
        "confidence": candidate.confidence,
        "promotion_type": promotion_type,
        "roi": roi,
        "draft": draft,
        "matched_atom_id": candidate.matched_atom_id,
        "created_at": created.isoformat() if created else None,
    }
