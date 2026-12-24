"""闭环质检 2.0 的复审上下文（review_history）：轮次、上一轮问题、变更需求与豁免。

review_history 是送审上下文，**不进业务快照、不参与 canonical_hash**——否则每轮
质检完成后 hash 必然变化，旧报告永远 stale。由 closure_review_service 在送审
payload 顶层与 scope 平级传入。

- round / mode：历次审核次数 + 1；round==1 为初审 initial，否则复审 recheck；
- previous_issues：上一轮未闭环的 blocker/clarify 精简清单（含指纹与需求）；
- changed_requirement_ids：与上一轮快照相比内容有变化或新增的需求 id；
- waived_fingerprints：当前生效豁免记忆的问题指纹（复审不再重复报）；
- resolved_fingerprints：当前生效的质检拍板决策记忆指纹（closure:<fp>），
  复审时对应同一指纹缺口视为已人工拍板结案，不再循环阻断（撤回即恢复检查）。
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlmodel import Session, col, select

from app.models import AuditEvent, ProjectMemory
from app.services.audit_service import CLOSURE_REVIEW_OBJECT_TYPE

# 与 closure_review_service.CLOSURE_REVIEW_ACTION 一致的留痕动作名。
REVIEW_ACTION = "reviewed"

_HASH_LENGTH = 12


def requirement_hash(row: dict[str, Any]) -> str:
    """单条需求的稳定内容 hash（排序 JSON 的 sha256 前缀；工时不参与）。"""
    payload = {key: value for key, value in row.items() if key != "estimate"}
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:_HASH_LENGTH]


def requirement_hashes(requirements: list[dict[str, Any]]) -> dict[str, str]:
    return {
        str(row.get("id")): requirement_hash(row)
        for row in requirements
        if isinstance(row, dict) and row.get("id")
    }


def _previous_review_events(session: Session, tenant_id: str, project_id: str) -> list[AuditEvent]:
    return list(
        session.exec(
            select(AuditEvent)
            .where(
                AuditEvent.tenant_id == tenant_id,
                AuditEvent.object_type == CLOSURE_REVIEW_OBJECT_TYPE,
                AuditEvent.object_id == project_id,
                AuditEvent.action == REVIEW_ACTION,
            )
            .order_by(col(AuditEvent.at).asc(), col(AuditEvent.id).asc())
        ).all()
    )


def _extract_fingerprint(
    row: ProjectMemory, *, scope_prefix: str, require_origin: str | None
) -> str | None:
    if isinstance(row.scope_key, str) and row.scope_key.startswith(scope_prefix):
        value = row.scope_key.removeprefix(scope_prefix).strip()
        if value:
            return value
    ref = row.source_ref if isinstance(row.source_ref, dict) else {}
    if require_origin and ref.get("origin") != require_origin:
        return None
    raw = ref.get("issue_fingerprint")
    value = str(raw).strip() if raw else ""
    return value or None


def _active_waiver_fingerprints(session: Session, tenant_id: str, project_id: str) -> list[str]:
    rows = session.exec(
        select(ProjectMemory).where(
            ProjectMemory.tenant_id == tenant_id,
            ProjectMemory.project_id == project_id,
            ProjectMemory.status == "active",
            ProjectMemory.category == "waiver",
        )
    ).all()
    fingerprints: list[str] = []
    for row in rows:
        value = _extract_fingerprint(row, scope_prefix="waiver:", require_origin=None)
        if value and value not in fingerprints:
            fingerprints.append(value)
    return fingerprints


def _active_resolved_fingerprints(session: Session, tenant_id: str, project_id: str) -> list[str]:
    """人工在质检里按指纹拍板写入的决策记忆（closure:<fp>）；撤回后自动失效。"""
    rows = session.exec(
        select(ProjectMemory).where(
            ProjectMemory.tenant_id == tenant_id,
            ProjectMemory.project_id == project_id,
            ProjectMemory.status == "active",
            ProjectMemory.category == "decision",
        )
    ).all()
    fingerprints: list[str] = []
    for row in rows:
        value = _extract_fingerprint(
            row, scope_prefix="closure:", require_origin="closure_review_fix"
        )
        if value and value not in fingerprints:
            fingerprints.append(value)
    return fingerprints


def build_review_history(
    session: Session,
    tenant_id: str,
    project_id: str,
    current_requirements: list[dict[str, Any]],
) -> dict[str, Any]:
    """从历次质检留痕构造复审上下文；首轮返回 round=1 / mode=initial。"""
    events = _previous_review_events(session, tenant_id, project_id)
    round_number = len(events) + 1
    waived_fingerprints = _active_waiver_fingerprints(session, tenant_id, project_id)
    resolved_fingerprints = _active_resolved_fingerprints(session, tenant_id, project_id)
    if not events:
        return {
            "round": round_number,
            "mode": "initial",
            "previous_issues": [],
            "changed_requirement_ids": [],
            "waived_fingerprints": waived_fingerprints,
            "resolved_fingerprints": resolved_fingerprints,
        }

    previous = events[-1]
    payload = previous.after if isinstance(previous.after, dict) else {}
    previous_issues: list[dict[str, Any]] = []
    for issue in payload.get("issues") or []:
        if not isinstance(issue, dict) or issue.get("severity") not in {"blocker", "clarify"}:
            continue
        previous_issues.append(
            {
                "fingerprint": str(issue.get("fingerprint") or ""),
                "title": str(issue.get("title") or ""),
                "requirement_ids": [
                    str(item) for item in (issue.get("requirement_ids") or []) if item
                ],
            }
        )
    previous_hashes = payload.get("requirement_hashes")
    current_hashes = requirement_hashes(current_requirements)
    if isinstance(previous_hashes, dict) and previous_hashes:
        changed = [
            req_id
            for req_id, digest in current_hashes.items()
            if previous_hashes.get(req_id) != digest
        ]
    else:
        # 上一轮没记录需求指纹（旧版本留痕）：无法精准对比，复审以「全部视为未变」
        # 保守处理，靠 previous_issues 对齐上一轮缺口，不发散新问题。
        changed = []
    return {
        "round": round_number,
        "mode": "recheck",
        "previous_issues": previous_issues,
        "changed_requirement_ids": changed,
        "waived_fingerprints": waived_fingerprints,
        "resolved_fingerprints": resolved_fingerprints,
    }
