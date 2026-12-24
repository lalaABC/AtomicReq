"""无冲突新增候选自动加入项目需求清单。"""

from __future__ import annotations

from sqlmodel import Session

from app.core.actor import Actor
from app.models import AgentAssemblyCandidate, AgentAssemblyRun
from app.schemas.capability import AssemblyReviewRequest
from app.services import agent_assembly_service

AUTO_APPLY_NOTE = "AI 澄清完成后自动加入清单"


def _is_clean_add_candidate(candidate: AgentAssemblyCandidate) -> tuple[bool, str]:
    """判断候选是否为可直接入表的无冲突新增项，并提取目标优先级。"""
    if candidate.status != "pending_review":
        return False, "P1"
    cfg = candidate.proposed_config if isinstance(candidate.proposed_config, dict) else {}
    change_type = str(cfg.get("change_type") or "add")
    if change_type != "add":
        return False, "P1"
    blocking_missing = [slot for slot in (candidate.missing_slots or []) if slot != "atom_instance"]
    if blocking_missing:
        return False, "P1"
    raw_priority = str(cfg.get("priority") or "P1").strip().upper()
    priority = raw_priority if raw_priority in ("P0", "P1", "P2") else "P1"
    return True, priority


def auto_apply_clean_candidates(
    session: Session,
    actor: Actor,
    project_id: str,
    run: AgentAssemblyRun,
    candidates: list[AgentAssemblyCandidate],
) -> int:
    """将无冲突新增候选自动写入 ProjectRequirement；变更与缺槽位候选留待人工确认。"""
    del project_id, run
    applied = 0
    for candidate in candidates:
        eligible, priority = _is_clean_add_candidate(candidate)
        if not eligible:
            continue
        result = agent_assembly_service.review_candidate(
            session,
            actor,
            candidate.id,
            AssemblyReviewRequest(
                decision="approve",
                priority=priority,
                note=AUTO_APPLY_NOTE,
            ),
        )
        if not result.get("deduped"):
            applied += 1
    return applied
