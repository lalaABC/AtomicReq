from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import conflict, not_found
from app.models import (
    Atom,
    AtomVersion,
    Baseline,
    Project,
    ProjectRequirement,
    ProjectReview,
    QuoteObservation,
    TestCase,
    TestCaseTrace,
)
from app.services import project_service
from app.services.common import (
    canonical_hash,
    estimate_total,
    estimate_totals,
    normalize_acceptance,
    round_hours,
)
from app.services.project_document.assembly import _build_item, build_context_from_items
from app.services.project_review_lifecycle import confirmation_questions
from app.services.project_review_snapshot import (
    approved_hours_diagnostic,
    verified_approved_snapshot,
)
from app.services.testcase_service import version_acceptance


def _document_source(
    session: Session,
    actor: Actor,
    project: Project,
    baseline_id: str | None,
    *,
    requirement_spec: bool,
) -> tuple[Baseline | None, dict[str, Any] | None, int, str | None]:
    """指定基线时只使用该版本，草稿修订不能改变早期文档的内容。"""
    if baseline_id:
        review = session.exec(
            select(ProjectReview).where(
                col(ProjectReview.project_id) == project.id,
                col(ProjectReview.tenant_id) == actor.tenant_id,
                col(ProjectReview.baseline_id) == baseline_id,
            )
        ).first()
    else:
        review = project_service.latest_review(session, project)
        if not review:
            return None, None, 1, None
        approved = review.status == "approved" and project.draft_base_version != review.version
        pending = requirement_spec and review.status in {"submitted", "pending_approval"}
        if not (approved or pending):
            return None, None, review.version + 1, None
        baseline_id = review.baseline_id

    baseline = session.get(Baseline, baseline_id)
    if (
        baseline is None
        or baseline.tenant_id != actor.tenant_id
        or baseline.project_id != project.id
    ):
        raise not_found("baseline", baseline_id)
    if review and review.status == "approved":
        snapshot = verified_approved_snapshot(review, baseline)
        if requirement_spec and approved_hours_diagnostic(review, snapshot):
            snapshot = {**snapshot, "hours_unverified": True}
        return baseline, snapshot, review.version, review.approved_hash
    if not requirement_spec:
        return baseline, None, 0, None
    if canonical_hash(baseline.snapshot) != baseline.content_hash or (
        review and review.baseline_hash != baseline.content_hash
    ):
        raise conflict("REVIEW_BASELINE_MISMATCH", "所选基线内容与锁版记录不一致")
    return baseline, baseline.snapshot, review.version if review else 0, None


def _document_metadata(
    session: Session,
    actor: Actor,
    project: Project,
    snapshot: dict[str, Any] | None,
    *,
    requirement_spec: bool,
) -> dict[str, Any]:
    if snapshot is not None:
        detail = snapshot.get("project")
        if not isinstance(detail, dict) or not all(detail.get(k) for k in ("id", "code", "name")):
            raise conflict("REVIEW_SNAPSHOT_MISSING", "所选版本缺少项目资料，无法生成文档")
    else:
        detail = project.model_dump(include={"id", "code", "name", "industry", "region", "stage"})
    if not requirement_spec:
        return {"project": detail}
    if snapshot is not None:
        questions = snapshot.get("confirmation_questions") or []
    else:
        detail.update(endpoints=project.endpoints, tech_stack=project.tech_stack)
        questions = confirmation_questions(session, actor, project.id)
    return {
        "project": detail,
        "confirmation_questions": questions,
        "hours_unverified": bool(snapshot and snapshot.get("hours_unverified")),
    }


def _cases_for_requirement(session: Session, requirement_id: str) -> list[TestCase]:
    traces = session.exec(
        select(TestCaseTrace).where(col(TestCaseTrace.requirement_id) == requirement_id)
    ).all()
    return [
        case for trace in traces if (case := session.get(TestCase, trace.test_case_id)) is not None
    ]


def _assemble_sections(
    session: Session,
    requirements: Sequence[ProjectRequirement],
    snapshot: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if snapshot is not None:
        sections = []
        refs = []
        for item in snapshot.get("requirements", []):
            version = item.get("atom_version") or {}
            atom = item.get("atom") or {}
            key = f"REQ-{item['code']}"
            sections.append(
                {
                    "key": key,
                    "title": f"[{item['code']}] {item['name']}",
                    "requirement": {**item, "id": item.get("requirement_id") or item.get("id")},
                    "atom": atom,
                    "atom_version": version,
                    "acceptance": normalize_acceptance(
                        item.get("acceptance_overrides") or version.get("acceptance") or []
                    ),
                    "test_cases": [],
                }
            )
            if atom and version:
                refs.append(_section_ref(key, atom, version))
        return sections, refs
    sections = []
    refs = []
    for requirement in requirements:
        version = (
            session.get(AtomVersion, requirement.atom_version_id)
            if requirement.atom_version_id
            else None
        )
        atom = session.get(Atom, version.atom_id) if version else None
        criteria = version_acceptance(session, version) if version else []
        cases = _cases_for_requirement(session, requirement.id)
        section = _live_section(requirement, version, atom, criteria, cases)
        sections.append(section)
        if atom and version:
            refs.append(
                _section_ref(
                    section["key"],
                    {"id": atom.id, "code": atom.code},
                    {
                        "id": version.id,
                        "semver": version.semver,
                        "content_hash": version.content_hash,
                    },
                )
            )
    return sections, refs


def _section_ref(key: str, atom: dict[str, Any], version: dict[str, Any]) -> dict[str, Any]:
    return {
        "section": key,
        "type": "atom",
        "id": atom.get("id"),
        "version_id": version.get("id"),
        "code": atom.get("code"),
        "semver": version.get("semver"),
        "content_hash": version.get("content_hash"),
    }


def _live_section(requirement, version, atom, criteria, cases) -> dict[str, Any]:
    return {
        "key": f"REQ-{requirement.code}",
        "title": f"[{requirement.code}] {requirement.name}",
        "requirement": {
            "id": requirement.id,
            "code": requirement.code,
            "name": requirement.name,
            "origin": requirement.origin,
            "custom_module_path": requirement.custom_module_path,
            "description": requirement.description,
            "priority": requirement.priority,
            "role": requirement.role,
            "terminal": requirement.terminal,
            "page_name": requirement.page_name,
            "layer": requirement.layer,
            "backend_dependencies": requirement.backend_dependencies,
            "status": requirement.status,
            "variant_config": requirement.variant_config,
            "project_rules": requirement.project_rules,
            "process_refs": requirement.process_refs,
            "exclusions": requirement.exclusions,
            "estimate": requirement.estimate,
            "estimate_total": estimate_total(requirement.estimate),
        },
        "atom": (
            {"id": atom.id, "code": atom.code, "name": atom.name, "module_path": atom.module_path}
            if atom
            else None
        ),
        "atom_version": {
            "id": version.id,
            "semver": version.semver,
            "statement": version.statement,
            "scope": version.scope,
            "content": version.content,
            "rules": version.rules,
            "exclusions": version.exclusions,
            "acceptance": criteria,
        }
        if version
        else None,
        "acceptance": normalize_acceptance(requirement.acceptance_overrides) or criteria,
        "test_cases": [
            {
                "code": case.code,
                "title": case.title,
                "preconditions": case.preconditions,
                "steps": case.steps,
                "expected": case.expected,
                "category": case.category,
                "priority": case.priority,
                "review_status": case.review_status,
            }
            for case in cases
        ],
    }


def _test_case_text(case: dict[str, Any]) -> str:
    statuses = {"generated_draft": "草稿", "approved": "已批准", "rejected": "已驳回"}
    status = statuses.get(str(case.get("review_status")), "状态未记录")
    steps = " / ".join(map(str, case.get("steps") or []))
    expected = " / ".join(map(str, case.get("expected") or []))
    return (
        f"{case['code']} {case['title']}（{status}）"
        f"　前提：{case.get('preconditions') or '—'}　步骤：{steps or '—'}　预期：{expected or '—'}"
    )


def archived_context(
    rendered: dict[str, Any], *, session: Session | None = None, tenant_id: str = ""
) -> dict[str, Any]:
    """归档保留内部验收和测试记录，按所选版本的条目生成同一份需求文档。"""
    baseline = rendered.get("baseline") or {}
    items = []
    for section in rendered["sections"]:
        requirement = section["requirement"]
        atom = section.get("atom") or {}
        version = section.get("atom_version") or {}
        row = {
            **requirement,
            "module_path": requirement.get("custom_module_path")
            or requirement.get("module_path")
            or atom.get("module_path"),
            "atom_code": atom.get("code") or requirement.get("atom_code"),
            "semver": version.get("semver") or requirement.get("semver"),
            "acceptance_overrides": section.get("acceptance")
            or requirement.get("acceptance_overrides"),
        }
        item = _build_item(
            session,
            tenant_id,
            row,
            version,
            allow_asset_lookup=session is not None and not baseline,
        )
        item["test_cases"] = [_test_case_text(case) for case in section.get("test_cases") or []]
        items.append(item)

    totals = estimate_totals(item["estimate"] for item in items if item["status"] == "included")
    detail = {
        **rendered["project"],
        "revision": rendered.get("revision"),
        "baseline_version": baseline.get("version"),
        "revision_locked": bool(baseline),
        "approved_hash": rendered.get("approved_hash"),
        "approved_hours_diagnostic": rendered.get("hours_unverified"),
        "generated_at": rendered.get("generated_at"),
        "totals": totals,
        "total_hours": round_hours(sum(totals.values())),
    }
    context = build_context_from_items(
        detail, items, "internal", rendered.get("confirmation_questions") or []
    )
    return context


def _quote_observations(session: Session, actor: Actor, project_id: str, template, snapshot):
    if snapshot is not None and template.kind == "quote_confirmation":
        return snapshot.get("quote_observations", [])
    if template.kind != "quote_confirmation":
        return []
    return [
        {
            "raw_text": row.raw_text,
            "hours_min": row.hours_min,
            "hours_max": row.hours_max,
            "price_min": row.price_min,
            "price_max": row.price_max,
            "tax_note": row.tax_note,
        }
        for row in session.exec(
            select(QuoteObservation).where(
                QuoteObservation.project_id == project_id,
                QuoteObservation.tenant_id == actor.tenant_id,
            )
        ).all()
    ]
