from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import (
    Atom,
    AtomVersion,
    Baseline,
    BaselineItem,
    Project,
    ProjectRequirement,
    QuoteObservation,
    TestCaseTrace,
)
from app.services import audit_service
from app.services.common import (
    canonical_hash,
    estimate_total,
    estimate_totals,
    normalize_acceptance,
    normalize_estimate,
    round_hours,
)
from app.services.testcase_service import version_acceptance

BASELINE_KINDS = {"Q", "S", "D"}


def _require_project(session: Session, project_id: str, tenant_id: str) -> Project:
    project = session.get(Project, project_id)
    if project is None or project.tenant_id != tenant_id:
        raise not_found("project", project_id)
    return project


def build_snapshot(session: Session, project_id: str, kind: str, tenant_id: str) -> dict[str, Any]:
    if kind not in BASELINE_KINDS:
        raise bad_request("INVALID_BASELINE_KIND", f"kind must be one of {sorted(BASELINE_KINDS)}")
    project = _require_project(session, project_id, tenant_id)

    requirements = session.exec(
        select(ProjectRequirement)
        .where(
            ProjectRequirement.project_id == project_id,
            ProjectRequirement.tenant_id == tenant_id,
        )
        .order_by(ProjectRequirement.code)
    ).all()
    items: list[dict[str, Any]] = []
    for requirement in requirements:
        version = (
            session.get(AtomVersion, requirement.atom_version_id)
            if requirement.atom_version_id
            else None
        )
        atom = session.get(Atom, version.atom_id) if version else None
        case_ids = [
            trace.test_case_id
            for trace in session.exec(
                select(TestCaseTrace).where(TestCaseTrace.requirement_id == requirement.id)
            ).all()
        ]
        item = {
            "requirement_id": requirement.id,
            "origin": requirement.origin,
            "custom_module_path": requirement.custom_module_path,
            "description": requirement.description,
            "auto_added": requirement.auto_added,
            "source_requirement_id": requirement.source_requirement_id,
            "dependency_id": requirement.dependency_id,
            "capability_template_id": requirement.capability_template_id,
            "capability_template_version_id": requirement.capability_template_version_id,
            "module_id": requirement.module_id,
            "assembly_run_id": requirement.assembly_run_id,
            "assembly_candidate_id": requirement.assembly_candidate_id,
            "process_refs": requirement.process_refs,
            "source": requirement.source,
            "code": requirement.code,
            "name": requirement.name,
            "status": requirement.status,
            "priority": requirement.priority,
            "role": requirement.role,
            "terminal": requirement.terminal,
            "atom": (
                {
                    "id": atom.id,
                    "code": atom.code,
                    "name": atom.name,
                    "module_path": atom.module_path,
                }
                if atom
                else None
            ),
            "atom_version": (
                {
                    "id": version.id,
                    "semver": version.semver,
                    "content_hash": version.content_hash,
                    "statement": version.statement,
                    "scope": version.scope,
                    "rules": version.rules,
                    "exclusions": version.exclusions,
                    "acceptance": version_acceptance(session, version),
                }
                if version
                else None
            ),
            "variant_config": requirement.variant_config,
            "derived_variant_id": requirement.derived_variant_id,
            "project_rules": requirement.project_rules,
            "exclusions": requirement.exclusions,
            "acceptance_overrides": normalize_acceptance(requirement.acceptance_overrides),
            "estimate": normalize_estimate(requirement.estimate),
            "estimate_total": estimate_total(requirement.estimate),
            "test_case_ids": case_ids,
        }
        items.append(item)

    totals = estimate_totals(requirement.estimate for requirement in requirements)
    quote_observations = [
        {
            "id": row.id,
            "raw_text": row.raw_text,
            "hours_min": row.hours_min,
            "hours_max": row.hours_max,
            "price_min": row.price_min,
            "price_max": row.price_max,
            "currency": row.currency,
            "tax_note": row.tax_note,
            "confidence": row.confidence,
        }
        for row in session.exec(
            select(QuoteObservation).where(
                QuoteObservation.project_id == project_id,
                QuoteObservation.tenant_id == tenant_id,
            )
        ).all()
    ]

    return {
        "schema": "atomicreq.baseline.v1",
        "kind": kind,
        "generated_at": datetime.now(UTC).isoformat(),
        "project": {
            "id": project.id,
            "code": project.code,
            "name": project.name,
            "customer_id": project.customer_id,
            "industry": project.industry,
            "region": project.region,
            "stage": project.stage,
        },
        "requirements": items,
        "quote_observations": quote_observations,
        "totals": totals,
        "total_hours": round_hours(sum(totals.values())),
    }


def create_baseline(
    session: Session, actor: Actor, project_id: str, kind: str, version: str, snapshot=None
) -> Baseline:
    _require_project(session, project_id, actor.tenant_id)
    if kind not in BASELINE_KINDS:
        raise bad_request("INVALID_BASELINE_KIND", f"kind must be one of {sorted(BASELINE_KINDS)}")
    if session.exec(
        select(Baseline).where(
            Baseline.tenant_id == actor.tenant_id,
            Baseline.project_id == project_id,
            Baseline.kind == kind,
            Baseline.version == version,
        )
    ).first():
        raise conflict("BASELINE_EXISTS", f"Baseline {kind}/{version} already exists")

    payload = snapshot or build_snapshot(session, project_id, kind, actor.tenant_id)
    now = datetime.now(UTC)
    baseline = Baseline(
        tenant_id=actor.tenant_id,
        project_id=project_id,
        kind=kind,
        version=version,
        snapshot=payload,
        content_hash=canonical_hash(payload),
        approved_by=actor.id,
        approved_at=now,
        effective_at=now,
    )
    session.add(baseline)
    _write_baseline_items(session, baseline, payload)
    audit_service.record(
        session,
        actor,
        object_type="baseline",
        object_id=baseline.id,
        action="published",
        after={
            "project_id": project_id,
            "kind": kind,
            "version": version,
            "hash": baseline.content_hash,
        },
    )
    session.commit()
    session.refresh(baseline)
    return baseline


def _write_baseline_items(session: Session, baseline: Baseline, payload: dict[str, Any]) -> None:
    for item in payload.get("requirements") or []:
        code = item.get("code")
        if not code:
            continue
        atom = item.get("atom") or {}
        version = item.get("atom_version") or {}
        session.add(
            BaselineItem(
                tenant_id=baseline.tenant_id,
                baseline_id=baseline.id,
                project_id=baseline.project_id,
                requirement_id=item.get("requirement_id"),
                atom_id=atom.get("id"),
                atom_version_id=version.get("id"),
                code=code,
                name=item.get("name"),
                status=item.get("status"),
                priority=item.get("priority"),
                role=item.get("role"),
                terminal=item.get("terminal"),
                variant_config=item.get("variant_config") or {},
                estimate=item.get("estimate") or {},
                estimate_total=float(item.get("estimate_total") or 0),
            )
        )


def list_baseline_items(session: Session, baseline_id: str, tenant_id: str) -> list[BaselineItem]:
    baseline = get_baseline(session, baseline_id, tenant_id)
    return list(
        session.exec(
            select(BaselineItem)
            .where(
                BaselineItem.baseline_id == baseline.id,
                BaselineItem.tenant_id == tenant_id,
            )
            .order_by(BaselineItem.code)
        ).all()
    )


def verify_baseline(session: Session, baseline_id: str, tenant_id: str) -> dict[str, Any]:
    baseline = session.get(Baseline, baseline_id)
    if baseline is None or baseline.tenant_id != tenant_id:
        raise not_found("baseline", baseline_id)
    actual = canonical_hash(baseline.snapshot)
    return {
        "baseline_id": baseline.id,
        "kind": baseline.kind,
        "version": baseline.version,
        "expected_hash": baseline.content_hash,
        "actual_hash": actual,
        "match": actual == baseline.content_hash,
    }


def list_baselines(session: Session, project_id: str, tenant_id: str) -> list[Baseline]:
    _require_project(session, project_id, tenant_id)
    return list(
        session.exec(
            select(Baseline)
            .where(
                Baseline.project_id == project_id,
                Baseline.tenant_id == tenant_id,
            )
            .order_by(col(Baseline.created_at).desc())
        ).all()
    )


def get_baseline(session: Session, baseline_id: str, tenant_id: str) -> Baseline:
    baseline = session.get(Baseline, baseline_id)
    if baseline is None or baseline.tenant_id != tenant_id:
        raise not_found("baseline", baseline_id)
    return baseline
