from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import (
    AcceptanceCriterion,
    Atom,
    AtomVersion,
    Project,
    ProjectRequirement,
    TestCase,
    TestCaseTrace,
)
from app.models.base import utcnow
from app.services import audit_service, project_service
from app.services.common import normalize_acceptance

CATEGORY_TO_TEST = {
    "main": "functional",
    "exception": "negative",
    "boundary": "boundary",
    "permission": "permission",
    "nfr": "nfr",
}


def _validate_owner(session: Session, owner_type: str, owner_id: str, tenant_id: str):
    if owner_type == "atom_version":
        version = session.get(AtomVersion, owner_id)
        if version is None or version.tenant_id != tenant_id:
            raise not_found("atom_version", owner_id)
        if version.status not in {"draft", "review"}:
            raise conflict(
                "VERSION_IMMUTABLE",
                "Acceptance criteria can only be added to a draft/review version",
            )
        return version
    if owner_type == "project_requirement":
        requirement = session.get(ProjectRequirement, owner_id)
        if requirement is None or requirement.tenant_id != tenant_id:
            raise not_found("project_requirement", owner_id)
        return requirement
    raise bad_request(
        "INVALID_OWNER_TYPE", "owner_type must be atom_version or project_requirement"
    )


def add_criterion(
    session: Session, actor: Actor, owner_type: str, owner_id: str, payload
) -> AcceptanceCriterion:
    _validate_owner(session, owner_type, owner_id, actor.tenant_id)
    existing = session.exec(
        select(AcceptanceCriterion).where(
            AcceptanceCriterion.owner_type == owner_type,
            AcceptanceCriterion.owner_id == owner_id,
        )
    ).all()
    seq = payload.seq or (max((row.seq for row in existing), default=0) + 1)
    if any(row.seq == seq for row in existing):
        raise conflict("CRITERION_SEQ_EXISTS", f"Criterion seq already exists: {seq}")
    criterion = AcceptanceCriterion(
        owner_type=owner_type,
        owner_id=owner_id,
        seq=seq,
        scenario=payload.scenario,
        given=payload.given,
        when=payload.when,
        then=payload.then,
        variant_condition=payload.variant_condition,
        category=payload.category,
    )
    session.add(criterion)
    audit_service.record(
        session,
        actor,
        object_type="acceptance_criterion",
        object_id=criterion.id,
        action="created",
        after={"owner_type": owner_type, "owner_id": owner_id, "seq": seq},
    )
    session.commit()
    session.refresh(criterion)
    return criterion


def list_criteria(session: Session, owner_type: str, owner_id: str) -> list[AcceptanceCriterion]:
    return list(
        session.exec(
            select(AcceptanceCriterion)
            .where(
                AcceptanceCriterion.owner_type == owner_type,
                AcceptanceCriterion.owner_id == owner_id,
            )
            .order_by(col(AcceptanceCriterion.seq))
        ).all()
    )


def list_version_criteria(
    session: Session, version_id: str, tenant_id: str
) -> list[AcceptanceCriterion]:
    version = session.get(AtomVersion, version_id)
    if version is None or version.tenant_id != tenant_id:
        raise not_found("atom_version", version_id)
    return list_criteria(session, "atom_version", version_id)


def version_acceptance(session: Session, version: AtomVersion) -> list[dict[str, Any]]:
    return version_acceptance_by_id(session, {version.id: version})[version.id]


def version_acceptance_by_id(
    session: Session, versions: dict[str, AtomVersion]
) -> dict[str, list[dict[str, Any]]]:
    """按已校验租户的标准版本批量读取补录验收，同一版本同一序号以补录内容为准。"""
    if not versions:
        return {}
    criteria = {
        key: {item["seq"]: item for item in normalize_acceptance(version.acceptance)}
        for key, version in versions.items()
    }
    rows = session.exec(
        select(AcceptanceCriterion).where(
            col(AcceptanceCriterion.owner_type) == "atom_version",
            col(AcceptanceCriterion.owner_id).in_(versions.keys()),
        )
    ).all()
    for row in rows:
        entry = criteria[row.owner_id].setdefault(row.seq, {})
        entry.update(
            row.model_dump(
                include={
                    "seq",
                    "scenario",
                    "given",
                    "when",
                    "then",
                    "variant_condition",
                    "category",
                }
            )
        )
    return {key: [entries[seq] for seq in sorted(entries)] for key, entries in criteria.items()}


def _safe_code(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in value).strip("-")


def generate_for_version(
    session: Session, actor: Actor, version_id: str, project_id: str | None = None
) -> list[TestCase]:
    version = session.get(AtomVersion, version_id)
    if version is None or version.tenant_id != actor.tenant_id:
        raise not_found("atom_version", version_id)
    atom = session.get(Atom, version.atom_id)
    if atom is None or atom.tenant_id != actor.tenant_id:
        raise not_found("atom", version.atom_id)
    if project_id:
        project = session.get(Project, project_id)
        if project is None or project.tenant_id != actor.tenant_id:
            raise not_found("project", project_id)
    criteria = list_criteria(session, "atom_version", version_id)
    if not criteria:
        raise conflict("NO_ACCEPTANCE_CRITERIA", "No acceptance criteria to generate from")

    created: list[TestCase] = []
    for criterion in criteria:
        code = _safe_code(f"TC-{atom.code}-{version.semver}-{criterion.seq:02d}")
        if session.exec(
            select(TestCase).where(TestCase.tenant_id == actor.tenant_id, TestCase.code == code)
        ).first():
            continue
        case = TestCase(
            tenant_id=actor.tenant_id,
            code=code,
            project_id=project_id,
            title=criterion.scenario,
            preconditions=criterion.given,
            steps=[criterion.when] if criterion.when else [],
            expected=[criterion.then] if criterion.then else [],
            category=CATEGORY_TO_TEST.get(criterion.category, "functional"),
            priority="P0" if criterion.category == "main" else "P1",
            test_data=(
                {"variant_condition": criterion.variant_condition}
                if criterion.variant_condition
                else {}
            ),
            review_status="generated_draft",
            generated_by=f"atom:{version_id}",
        )
        session.add(case)
        session.flush()
        session.add(
            TestCaseTrace(
                test_case_id=case.id,
                criterion_id=criterion.id,
                requirement_id=None,
                coverage_type="criterion",
            )
        )
        created.append(case)

    audit_service.record(
        session,
        actor,
        object_type="test_case_batch",
        object_id=version_id,
        action="generated",
        after={"atom_version_id": version_id, "created": len(created)},
    )
    session.commit()
    for case in created:
        session.refresh(case)
    return created


def generate_for_project(session: Session, actor: Actor, project_id: str) -> list[TestCase]:
    project = session.get(Project, project_id)
    if project is None or project.tenant_id != actor.tenant_id:
        raise not_found("project", project_id)
    requirements = list(
        session.exec(
            select(ProjectRequirement).where(
                ProjectRequirement.project_id == project_id,
                ProjectRequirement.tenant_id == actor.tenant_id,
            )
        ).all()
    )
    created: list[TestCase] = []
    for requirement in requirements:
        version = (
            session.get(AtomVersion, requirement.atom_version_id)
            if requirement.atom_version_id
            else None
        )
        if version is None:
            continue
        criteria = list_criteria(session, "atom_version", version.id)
        for criterion in criteria:
            code = _safe_code(f"TC-{requirement.code}-{criterion.seq:02d}")
            if session.exec(
                select(TestCase).where(TestCase.tenant_id == actor.tenant_id, TestCase.code == code)
            ).first():
                continue
            case = TestCase(
                tenant_id=actor.tenant_id,
                code=code,
                project_id=project_id,
                title=f"{requirement.name} / {criterion.scenario}",
                preconditions=criterion.given,
                steps=[criterion.when] if criterion.when else [],
                expected=[criterion.then] if criterion.then else [],
                category=CATEGORY_TO_TEST.get(criterion.category, "functional"),
                priority="P0" if criterion.category == "main" else "P1",
                test_data=(
                    {"variant_condition": criterion.variant_condition}
                    if criterion.variant_condition
                    else {}
                ),
                review_status="generated_draft",
                generated_by=f"project:{project_id}",
            )
            session.add(case)
            session.flush()
            session.add(
                TestCaseTrace(
                    test_case_id=case.id,
                    criterion_id=criterion.id,
                    requirement_id=requirement.id,
                    coverage_type="requirement",
                )
            )
            created.append(case)
    audit_service.record(
        session,
        actor,
        object_type="test_case_batch",
        object_id=project_id,
        action="generated",
        after={"project_id": project_id, "created": len(created)},
    )
    session.commit()
    for case in created:
        session.refresh(case)
    return created


def review_case(session: Session, actor: Actor, case_id: str, status: str) -> TestCase:
    case = session.get(TestCase, case_id)
    if case is None or case.tenant_id != actor.tenant_id:
        raise not_found("test_case", case_id)
    if case.project_id:
        project_service.require_project_access(session, case.project_id, actor)
    if status not in {"approved", "rejected", "generated_draft"}:
        raise bad_request("INVALID_REVIEW_STATUS", f"Invalid review status: {status}")
    before = case.review_status
    case.review_status = status
    case.updated_at = utcnow()
    session.add(case)
    audit_service.record(
        session,
        actor,
        object_type="test_case",
        object_id=case.id,
        action="reviewed",
        before={"review_status": before},
        after={"review_status": status},
    )
    session.commit()
    session.refresh(case)
    return case


def list_cases(session: Session, tenant_id: str, project_id: str | None = None) -> list[TestCase]:
    statement = select(TestCase).where(TestCase.tenant_id == tenant_id)
    if project_id:
        statement = statement.where(TestCase.project_id == project_id)
    return list(session.exec(statement.order_by(col(TestCase.created_at))).all())


def coverage(session: Session, project_id: str, tenant_id: str) -> dict[str, Any]:
    project = session.get(Project, project_id)
    if project is None or project.tenant_id != tenant_id:
        raise not_found("project", project_id)
    requirements = list(
        session.exec(
            select(ProjectRequirement).where(
                ProjectRequirement.project_id == project_id,
                ProjectRequirement.tenant_id == tenant_id,
            )
        ).all()
    )
    details: list[dict[str, Any]] = []
    for requirement in requirements:
        criteria = (
            list_criteria(session, "atom_version", requirement.atom_version_id)
            if requirement.atom_version_id
            else []
        )
        traces = session.exec(
            select(TestCaseTrace).where(TestCaseTrace.requirement_id == requirement.id)
        ).all()
        case_ids = {trace.test_case_id for trace in traces}
        approved = 0
        for case_id in case_ids:
            case = session.get(TestCase, case_id)
            if case and case.review_status == "approved":
                approved += 1
        details.append(
            {
                "requirement_id": requirement.id,
                "code": requirement.code,
                "name": requirement.name,
                "criteria_count": len(criteria),
                "case_count": len(case_ids),
                "approved_case_count": approved,
                "has_acceptance": len(criteria) > 0,
                "has_approved_case": approved > 0,
            }
        )
    total = len(details)
    with_acceptance = sum(1 for item in details if item["has_acceptance"])
    with_approved = sum(1 for item in details if item["has_approved_case"])
    return {
        "project_id": project_id,
        "requirements_total": total,
        "requirements_with_acceptance": with_acceptance,
        "requirements_with_approved_case": with_approved,
        "acceptance_coverage": round(with_acceptance / total, 4) if total else 0.0,
        "approved_case_coverage": round(with_approved / total, 4) if total else 0.0,
        "end_to_end_covered": total > 0 and with_approved == total,
        "uncovered_requirements": [
            {"code": item["code"], "name": item["name"]}
            for item in details
            if not item["has_approved_case"]
        ],
        "items": details,
    }
