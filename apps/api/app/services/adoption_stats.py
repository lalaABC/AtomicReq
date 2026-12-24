"""需求装配 Agent 建议采纳率统计：只读，按租户隔离，不写库。

口径（与后端 RLS 一致，查询前 SET app.tenant_id）：
- 采纳率 = agent_assembly_review.decision='approve' 的条数 ÷ 全部已裁决条数。
- 待审数 = 候选 status ∈ pending_review / review_required 的条数。
- 重提数 = 被驳回候选，且其规范化名与同项目「已采纳或待审候选」规范化名相同者。
  规范化口径与 ai_requirement_chat_candidates._normalize_name 完全一致。
- 零候选轮次占比 = 没有任何候选的 run 占全部 run 的比例。

去重修复分段点 = 提交 e1364e8（2026-12-05 12:46:47 +0800 / 04:46:47 UTC）。
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import text
from sqlmodel import Session, col, select

from app.core.rls_context import bind_tenant
from app.models import (
    AgentAssemblyCandidate,
    AgentAssemblyReview,
    AgentAssemblyRun,
    Project,
)

# 与 ai_requirement_chat_candidates._normalize_name 完全一致
_NAME_NOISE_RE = re.compile(r"[\s\W_]+", re.UNICODE)
_PENDING_STATUSES = ("pending_review", "review_required")
DEDUPE_FIX_CUTOFF_UTC = "2026-12-05 04:46:47+00"


def _normalize_name(value: object) -> str:
    return _NAME_NOISE_RE.sub("", str(value or "")).lower()


@dataclass
class SegmentStats:
    """一个切分维度（版本 / 周 / 项目 / 全部）的采纳率读数。"""

    label: str
    runs: int = 0
    candidates: int = 0
    reviewed: int = 0
    approved: int = 0
    rejected: int = 0
    pending: int = 0
    zero_candidate_runs: int = 0

    def add_run(
        self, *, candidates: int, reviewed: int, approved: int, rejected: int, pending: int
    ) -> None:
        self.runs += 1
        self.candidates += candidates
        self.reviewed += reviewed
        self.approved += approved
        self.rejected += rejected
        self.pending += pending
        self.zero_candidate_runs += 1 if candidates == 0 else 0

    def as_dict(self) -> dict[str, object]:
        reviewed = self.reviewed
        return {
            "label": self.label,
            "runs": self.runs,
            "candidates": self.candidates,
            "reviewed": reviewed,
            "approved": self.approved,
            "rejected": self.rejected,
            "pending": self.pending,
            "adoption_rate": round(self.approved / reviewed, 4) if reviewed else 0.0,
            "zero_candidate_runs": self.zero_candidate_runs,
            "zero_candidate_rate": (
                round(self.zero_candidate_runs / self.runs, 4) if self.runs else 0.0
            ),
        }


@dataclass
class AdoptionReport:
    overall: SegmentStats
    by_version: list[SegmentStats]
    by_week: list[SegmentStats]
    by_project: list[SegmentStats]
    resubmitted: int

    def as_dict(self) -> dict[str, object]:
        return {
            "overall": self.overall.as_dict(),
            "by_version": [s.as_dict() for s in self.by_version],
            "by_week": [s.as_dict() for s in self.by_week],
            "by_project": [s.as_dict() for s in self.by_project],
            "resubmitted": self.resubmitted,
        }


def _week_key(run: AgentAssemblyRun) -> str:
    ic = run.created_at.isocalendar()
    return f"{ic.year}-W{ic.week:02d}"


def _candidate_name(cfg: object | None, object_label: str | None) -> str:
    config = cfg if isinstance(cfg, dict) else {}
    return _normalize_name(config.get("name") or object_label)


def compute_adoption(session: Session, tenant_id: str) -> AdoptionReport:
    """按租户隔离计算采纳率读数；只读，不写库。"""
    bind_tenant(session, tenant_id)

    runs = list(
        session.exec(select(AgentAssemblyRun).where(AgentAssemblyRun.tenant_id == tenant_id)).all()
    )
    run_ids = [r.id for r in runs]
    run_by_id = {r.id: r for r in runs}
    projects = {
        p.id: p.name
        for p in session.exec(select(Project).where(Project.tenant_id == tenant_id)).all()
    }
    candidates = (
        list(
            session.exec(
                select(AgentAssemblyCandidate).where(
                    AgentAssemblyCandidate.tenant_id == tenant_id,
                    col(AgentAssemblyCandidate.run_id).in_(run_ids),
                )
            ).all()
        )
        if run_ids
        else []
    )
    cand_by_run: dict[str, list[AgentAssemblyCandidate]] = defaultdict(list)
    cand_ids = []
    for c in candidates:
        cand_by_run[c.run_id].append(c)
        cand_ids.append(c.id)
    reviews = (
        list(
            session.exec(
                select(AgentAssemblyReview).where(
                    AgentAssemblyReview.tenant_id == tenant_id,
                    col(AgentAssemblyReview.candidate_id).in_(cand_ids),
                )
            ).all()
        )
        if cand_ids
        else []
    )
    review_by_cand = {rv.candidate_id: rv for rv in reviews}

    overall = SegmentStats(label="全部历史")
    versions: dict[str, SegmentStats] = {}
    weeks: dict[str, SegmentStats] = {}
    by_project: dict[str, SegmentStats] = {}

    for run in runs:
        run_cands = cand_by_run.get(run.id, [])
        run_reviews = [review_by_cand[c.id] for c in run_cands if c.id in review_by_cand]
        counts = {
            "candidates": len(run_cands),
            "reviewed": len(run_reviews),
            "approved": sum(1 for rv in run_reviews if rv.decision == "approve"),
            "rejected": sum(1 for rv in run_reviews if rv.decision == "reject"),
            "pending": sum(1 for c in run_cands if c.status in _PENDING_STATUSES),
        }
        version_label = run.prompt_version or "(未记录)"
        week = _week_key(run)
        proj_id = run.project_id or "(无项目)"
        segments = (
            overall,
            versions.setdefault(version_label, SegmentStats(label=version_label)),
            weeks.setdefault(week, SegmentStats(label=week)),
            by_project.setdefault(
                proj_id,
                SegmentStats(
                    label=projects.get(run.project_id, proj_id) if run.project_id else "(无项目)"
                ),
            ),
        )
        for seg in segments:
            seg.add_run(**counts)

    names_by_project: dict[str | None, set[str]] = defaultdict(set)
    rejected_named: list[tuple[str | None, str]] = []
    for c in candidates:
        run = run_by_id.get(c.run_id)
        proj = run.project_id if run else None
        nm = _candidate_name(c.proposed_config, c.object_label)
        if not nm:
            continue
        if c.status == "rejected":
            rejected_named.append((proj, nm))
        elif c.status == "approved" or c.status in _PENDING_STATUSES:
            names_by_project[proj].add(nm)
    resubmitted = sum(1 for proj, nm in rejected_named if nm in names_by_project.get(proj, set()))

    return AdoptionReport(
        overall=overall,
        by_version=[versions[k] for k in sorted(versions)],
        by_week=[weeks[k] for k in sorted(weeks)],
        by_project=[by_project[k] for k in sorted(by_project)],
        resubmitted=resubmitted,
    )


def _window_stats(
    session: Session, tenant_id: str, *, before: bool, label: str
) -> dict[str, object]:
    op = "<=" if before else ">"
    row = session.execute(
        text(
            f"""
            SELECT
                count(DISTINCT r.id) AS runs,
                count(DISTINCT c.id) AS candidates,
                count(DISTINCT v.id) AS reviewed,
                count(*) FILTER (WHERE v.decision='approve') AS approved,
                count(*) FILTER (WHERE v.decision='reject') AS rejected,
                count(*) FILTER (WHERE c.status IN ('pending_review','review_required')) AS pending,
                count(DISTINCT r.id) FILTER (WHERE NOT EXISTS (
                    SELECT 1 FROM agent_assembly_candidate c2 WHERE c2.run_id=r.id
                )) AS zero_candidate_runs
            FROM agent_assembly_run r
            LEFT JOIN agent_assembly_candidate c ON c.run_id=r.id
            LEFT JOIN agent_assembly_review v ON v.candidate_id=c.id
            WHERE r.tenant_id=:tid AND r.created_at {op} CAST(:cutoff AS timestamptz)
            """
        ),
        {"tid": tenant_id, "cutoff": DEDUPE_FIX_CUTOFF_UTC},
    ).one()
    runs = int(row.runs or 0)
    reviewed = int(row.reviewed or 0)
    approved = int(row.approved or 0)
    zero = int(row.zero_candidate_runs or 0)
    return {
        "label": label,
        "runs": runs,
        "candidates": int(row.candidates or 0),
        "reviewed": reviewed,
        "approved": approved,
        "rejected": int(row.rejected or 0),
        "pending": int(row.pending or 0),
        "adoption_rate": round(approved / reviewed, 4) if reviewed else 0.0,
        "zero_candidate_runs": zero,
        "zero_candidate_rate": round(zero / runs, 4) if runs else 0.0,
    }


def compute_adoption_with_cutoff(session: Session, tenant_id: str) -> dict[str, object]:
    """整体 + 去重修复前后两段，用于基线对照。"""
    report = compute_adoption(session, tenant_id)
    return {
        "tenant_id": tenant_id,
        "overall": report.overall.as_dict(),
        "by_version": [s.as_dict() for s in report.by_version],
        "by_week": [s.as_dict() for s in report.by_week],
        "by_project": [s.as_dict() for s in report.by_project],
        "resubmitted": report.resubmitted,
        "after_dedupe_fix": _window_stats(session, tenant_id, before=False, label="去重修复后"),
        "before_dedupe_fix": _window_stats(session, tenant_id, before=True, label="去重修复前"),
    }
