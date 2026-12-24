"""已批准评审快照与工时的校验、诊断和读模型。"""

from __future__ import annotations

from decimal import InvalidOperation
from math import isfinite
from typing import Any

from fastapi import HTTPException
from sqlmodel import Session

from app.core.actor import Actor
from app.core.errors import conflict
from app.models import Baseline, ProjectReview
from app.services.common import canonical_hash, estimate_total, round_hours
from app.services.project_review_common import (
    ESTIMATE_ROLES,
    _included_items,
    _require_review,
    _totals,
)


def _snapshot_rows(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for item in snapshot.get("requirements", []):
        atom, version = item.get("atom") or {}, item.get("atom_version") or {}
        rows.append(
            {
                **item,
                "id": item.get("requirement_id"),
                "origin": item.get("origin") or "reuse",
                "custom_module_path": item.get("custom_module_path"),
                "description": item.get("description"),
                "atom_id": atom.get("id"),
                "atom_code": atom.get("code"),
                "atom_name": atom.get("name"),
                "module_path": item.get("custom_module_path") or atom.get("module_path"),
                "atom_version_id": version.get("id"),
                "semver": version.get("semver"),
            }
        )
    return rows


def approved_workspace_rows(
    session: Session,
    actor: Actor,
    review: ProjectReview,
    baseline: Baseline | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """工作区读模型：锁定行 + 批准工时诊断。

    工时无法核实时不抛 409：一次稀疏批准否则会把项目锁成既导不出、也开不了修订
    的状态。导出路径仍由 _approved_hours 严格拦截，诊断随行返回供界面提示修复。
    """
    snapshot = _verify_approved(review, actor, session, baseline=baseline)
    return _snapshot_rows(snapshot), approved_hours_diagnostic(review, snapshot)


def verified_approved_snapshot(review: ProjectReview, baseline: Baseline | None) -> dict[str, Any]:
    """校验已批准快照：锁版基线与批准哈希必须同时成立。"""
    if review.status != "approved":
        raise conflict("REVIEW_NOT_APPROVED", "仅可导出已批准的评审版本")
    if not review.approved_hash or not review.approved_snapshot:
        raise conflict(
            "REVIEW_SNAPSHOT_MISSING", f"R{review.version} 缺少已批准快照或哈希，请核对评审记录"
        )
    if canonical_hash(review.approved_snapshot) != review.approved_hash:
        raise conflict("REVIEW_SNAPSHOT_MISMATCH", "Approved snapshot hash does not match")
    if (
        baseline is None
        or baseline.id != review.baseline_id
        or baseline.tenant_id != review.tenant_id
        or baseline.project_id != review.project_id
        or baseline.kind != "D"
        or baseline.content_hash != review.baseline_hash
        or canonical_hash(baseline.snapshot) != review.baseline_hash
    ):
        raise conflict("REVIEW_BASELINE_MISMATCH", "Locked baseline no longer matches")
    if not review.id.startswith("prev_mig_") and baseline.version != f"R{review.version}":
        raise conflict("REVIEW_VERSION_MISMATCH", "评审版本与锁定基线版本不一致")
    if not isinstance(review.approved_snapshot.get("requirements"), list):
        raise conflict("REVIEW_SNAPSHOT_MISSING", "批准快照缺少需求清单")
    return review.approved_snapshot


def _verify_approved(
    review: ProjectReview,
    actor: Actor,
    session: Session,
    baseline: Baseline | None = None,
) -> dict[str, Any]:
    """按操作者租户取回锁版基线后校验批准快照。

    baseline 允许调用方预取（列表页一次联表取回），避免逐项目重复查询。
    """
    if baseline is None:
        baseline = session.get(Baseline, review.baseline_id)
    if baseline is not None and baseline.tenant_id != actor.tenant_id:
        # 基线必须属于当前操作者的租户，否则按基线不匹配处理。
        baseline = None
    return verified_approved_snapshot(review, baseline)


def _selected_approval(
    session: Session,
    actor: Actor,
    project_id: str,
    review_id: str,
    version: int | None,
    approved_hash: str | None,
) -> tuple[ProjectReview, dict]:
    review = _require_review(session, project_id, review_id, actor)
    snapshot = _verify_approved(review, actor, session)
    if version is not None and version != review.version:
        raise conflict("REVIEW_VERSION_MISMATCH", "所选评审版本不匹配，请刷新评审历史")
    if approved_hash is not None and approved_hash != review.approved_hash:
        raise conflict("REVIEW_SNAPSHOT_MISMATCH", "所选批准哈希不匹配，请刷新评审历史")
    return review, snapshot


def _valid_approved_hours(value: Any) -> bool:
    if type(value) not in (int, float) or value < 0:
        return False
    try:
        return isfinite(value) and value == round_hours(value)
    except (InvalidOperation, OverflowError):
        return False


def _complete_approved_roles(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and value.keys() == set(ESTIMATE_ROLES)
        and all(_valid_approved_hours(hours) for hours in value.values())
    )


def _approved_hours_error(review: ProjectReview, field: str, reason: str):
    return conflict(
        "REVIEW_ESTIMATE_INCOMPLETE",
        f"R{review.version} 批准工时无法核实：{reason}",
        details={"field": field},
    )


def _approved_hours(review: ProjectReview, snapshot: dict) -> tuple[dict, float]:
    included = _included_items(snapshot)
    for item in included:
        estimate = item.get("estimate")
        label = item.get("code") or "需求"
        if not _complete_approved_roles(estimate):
            raise _approved_hours_error(review, "estimate", f"{label} 的五岗位明细缺失或无效")
        subtotal = item.get("estimate_total")
        try:
            matches = _valid_approved_hours(subtotal) and subtotal == estimate_total(estimate)
        except (InvalidOperation, OverflowError):
            matches = False
        if not matches:
            raise _approved_hours_error(
                review, "estimate_total", f"{label} 的需求小计缺失或与岗位明细不符"
            )
    archived = snapshot.get("totals")
    if not _complete_approved_roles(archived):
        raise _approved_hours_error(review, "totals", "批准的五岗位汇总缺失或无效")
    try:
        totals, total = _totals(included)
    except (InvalidOperation, OverflowError) as exc:
        raise _approved_hours_error(review, "totals", "岗位明细超出可汇总范围") from exc
    if archived != totals:
        raise _approved_hours_error(review, "totals", "批准岗位汇总与需求明细不符")
    if not _valid_approved_hours(snapshot.get("total_hours")) or snapshot["total_hours"] != total:
        raise _approved_hours_error(review, "total_hours", "快照总工时缺失或与岗位合计不符")
    if not _valid_approved_hours(review.total_hours_after) or review.total_hours_after != total:
        raise _approved_hours_error(review, "total_hours_after", "批准记录的总工时缺失或与快照不符")
    return totals, total


def approved_hours_diagnostic(
    review: ProjectReview, snapshot: dict[str, Any]
) -> dict[str, Any] | None:
    """把「批准工时无法核实」从 409 降级成可展示的诊断；可核实返回 None。"""
    try:
        _approved_hours(review, snapshot)
    except HTTPException as exc:
        if exc.status_code != 409:
            raise
        return exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
    return None
