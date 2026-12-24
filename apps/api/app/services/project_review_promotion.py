"""评审通过后的资产沉淀候选生成（含客户信息脱敏）。"""

from __future__ import annotations

import re
from typing import Any

from sqlmodel import Session, select

from app.core.actor import Actor
from app.models import CandidateRequirement, Customer, Project, ProjectReview
from app.services import candidate_service
from app.services.common import normalize_estimate
from app.services.project_review_common import _included_items

PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _desensitize_text(text: str | None, customer_terms: list[str]) -> str:
    cleaned = str(text or "").strip()
    if not cleaned:
        return ""
    for term in customer_terms:
        if term and len(term) >= 2:
            cleaned = cleaned.replace(term, "某客户")
    cleaned = PHONE_RE.sub("138****0000", cleaned)
    cleaned = EMAIL_RE.sub("***@example.com", cleaned)
    return cleaned


def _desensitize_acceptance(items: Any, customer_terms: list[str]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for raw in items or []:
        if isinstance(raw, dict):
            entry = {}
            for key, value in raw.items():
                entry[key] = (
                    _desensitize_text(value, customer_terms) if isinstance(value, str) else value
                )
            result.append(entry)
        elif isinstance(raw, str) and raw.strip():
            result.append({"scenario": _desensitize_text(raw, customer_terms), "category": "main"})
    return result


def _promotion_customer_terms(session, actor, project) -> list[str]:
    if not project.customer_id:
        return []
    customer = session.get(Customer, project.customer_id)
    if customer is None or customer.tenant_id != actor.tenant_id:
        return []
    return [
        value.strip()
        for value in [customer.name, *(customer.aliases or [])]
        if isinstance(value, str) and value.strip()
    ]


def _existing_promotion_sources(session, actor, project) -> set[str]:
    result = set()
    candidates = session.exec(
        select(CandidateRequirement).where(
            CandidateRequirement.tenant_id == actor.tenant_id,
            CandidateRequirement.project_id == project.id,
        )
    ).all()
    for row in candidates:
        draft = row.draft if isinstance(row.draft, dict) else {}
        if draft.get("source_requirement_id"):
            result.add(str(draft["source_requirement_id"]))
    return result


def _promotion_candidate(actor, project, review, item, customer_terms, index):
    origin = str(item.get("origin") or "reuse")
    req_id = str(item.get("requirement_id") or "")
    atom = item.get("atom") or {}
    atom_version = item.get("atom_version") or {}
    raw_name = item.get("name") or atom.get("name") or "新沉淀标准功能"
    raw_statement = item.get("description") or atom_version.get("statement") or raw_name
    raw_module_path = item.get("custom_module_path") or atom.get("module_path") or "未分类"
    safe_name = _desensitize_text(raw_name, customer_terms)
    safe_statement = _desensitize_text(raw_statement, customer_terms) or safe_name
    safe_module_path = _desensitize_text(raw_module_path, customer_terms) or "未分类"
    estimate = normalize_estimate(item.get("estimate") or {})
    roi = candidate_service.calculate_promotion_roi(
        candidate_service.sum_estimate_hours(estimate), 0.32
    )
    req_code = str(item.get("code") or req_id[-6:] or f"PROMO-{index + 1}").strip().upper()
    return CandidateRequirement(
        tenant_id=actor.tenant_id,
        project_id=project.id,
        raw_text=safe_statement,
        statement=safe_statement,
        module_path=safe_module_path,
        terminals=[str(item["terminal"])] if item.get("terminal") else [],
        roles=[str(item["role"])] if item.get("role") else [],
        confidence=0.85,
        review_status="pending",
        draft={
            "source_requirement_id": req_id,
            "source_review_id": review.id,
            "source_origin": origin,
            "code": f"PROMO-{req_code}",
            "name": safe_name,
            "statement": safe_statement,
            "module_path": safe_module_path,
            "estimate": estimate,
            "acceptance": _desensitize_acceptance(
                item.get("acceptance_overrides") or atom_version.get("acceptance") or [],
                customer_terms,
            ),
            "promotion_type": "standard_feature",
            "roi": roi,
        },
    )


def _create_promotion_candidates_for_approved_review(
    session: Session,
    actor: Actor,
    project: Project | None,
    review: ProjectReview,
    snapshot: dict[str, Any],
) -> int:
    """Idempotently push greenfield/variant included items into asset promotion queue."""
    if project is None:
        return 0

    customer_terms = _promotion_customer_terms(session, actor, project)
    existing_source_req_ids = _existing_promotion_sources(session, actor, project)

    created = 0
    for item in _included_items(snapshot):
        origin = str(item.get("origin") or "reuse")
        if origin not in {"greenfield", "variant"}:
            continue
        req_id = str(item.get("requirement_id") or "")
        if req_id and req_id in existing_source_req_ids:
            continue

        candidate = _promotion_candidate(actor, project, review, item, customer_terms, created)
        session.add(candidate)
        if req_id:
            existing_source_req_ids.add(req_id)
        created += 1

    return created
