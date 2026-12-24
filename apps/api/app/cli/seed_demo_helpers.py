"""Seeding helpers for the demo tenant (`app.cli.seed_demo`)."""

from __future__ import annotations

from typing import Any, cast

from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.taxonomy import family_code_for_module
from app.models import Atom, AtomFamily, Project
from app.schemas.atom import (
    AtomCreate,
    DerivedVariantCreate,
    ProjectCreate,
    ProjectRequirementCreate,
    VariantOptionCreate,
)
from app.services import (
    baseline_service,
    doc_service,
    project_service,
    testcase_service,
    variant_service,
)
from app.services.atom_version_service import publish_version
from app.services.atom_write_service import create_atom
from app.services.doc_service_export import export

REQUIREMENT_SPECS = [
    ("R-001", "REQ-EC-REFUND", {"refund_mode": "退到余额"}),
    ("R-002", "REQ-EC-COUPON", {"coupon_type": "满减"}),
    ("R-003", "REQ-EC-POINTS", {}),
    ("R-004", "REQ-EC-CART", {}),
]


def seed_atoms(
    session: Session,
    actor: Actor,
    payloads: list[AtomCreate],
    families: dict[str, AtomFamily],
    summary: dict[str, Any],
) -> dict[str, str]:
    version_by_code: dict[str, str] = {}
    for payload in payloads:
        existing = session.exec(
            select(Atom).where(Atom.tenant_id == actor.tenant_id, Atom.code == payload.code)
        ).first()
        if existing:
            summary["atoms_existing"] += 1
            version_by_code[payload.code] = existing.current_version_id or ""
            continue
        atom = create_atom(session, actor, payload)
        family = families[family_code_for_module(payload.module_path)]
        atom.family_id = family.id
        if not atom.tags:
            atom.tags = [
                family.name,
                *[str(alias) for alias in payload.aliases if len(str(alias)) <= 8][:3],
            ]
        session.add(atom)
        session.commit()
        version_id = cast(str, atom.current_version_id)
        variant = payload.variant
        if variant:
            option_payload = VariantOptionCreate(
                key=variant["key"],
                name=variant["name"],
                type=variant.get("type", "single_select"),
                options=variant.get("options", []),
                default_value=variant.get("default_value"),
                estimate_delta=variant.get("estimate_delta", {}),
            )
            variant_service.add_option(session, actor, version_id, option_payload)
        publish_version(session, actor, version_id)
        version_by_code[payload.code] = version_id
        summary["atoms_created"] += 1
    return version_by_code


def ensure_project(session: Session, actor: Actor) -> tuple[Project, bool]:
    project = session.exec(
        select(Project).where(
            Project.tenant_id == actor.tenant_id,
            Project.code == "PRJ-DEMO-001",
        )
    ).first()
    if project is not None:
        return project, False
    created = project_service.create_project(
        session,
        actor,
        ProjectCreate(
            code="PRJ-DEMO-001",
            name="云企科技 · 某商城小程序",
            industry="电商",
            region="郑州",
            stage="quoted",
        ),
    )
    return created, True


def seed_requirements(
    session: Session,
    actor: Actor,
    project: Project,
    version_by_code: dict[str, str],
    summary: dict[str, Any],
) -> None:
    for code, atom_code, config in REQUIREMENT_SPECS:
        version_id = version_by_code.get(atom_code)
        if not version_id:
            continue
        project_service.add_requirement(
            session,
            actor,
            project.id,
            ProjectRequirementCreate(
                code=code,
                atom_version_id=version_id,
                variant_config=config,
            ),
        )
        summary["requirements_created"] += 1


def seed_deliverables(
    session: Session,
    actor: Actor,
    project: Project,
    version_by_code: dict[str, str],
    summary: dict[str, Any],
) -> None:
    cases = testcase_service.generate_for_project(session, actor, project.id)
    summary["test_cases"] = len(cases)
    for case in cases[:2]:
        testcase_service.review_case(session, actor, case.id, "approved")
    baseline_service.create_baseline(session, actor, project.id, "Q", "1.0")
    doc_version = doc_service.assemble(session, actor, project.id, template_key="test_matrix")
    export(session, actor, doc_version.id, format="docx")
    export(session, actor, doc_version.id, format="md")
    _seed_derived_variant(session, actor, version_by_code)


def _seed_derived_variant(session: Session, actor: Actor, version_by_code: dict[str, str]) -> None:
    refund_version = version_by_code.get("REQ-EC-REFUND")
    if not refund_version:
        return
    existing_variant = session.exec(select(Atom).where(Atom.code == "REQ-EC-REFUND")).first()
    if not existing_variant:
        return
    variant_service.create_derived(
        session,
        actor,
        DerivedVariantCreate(
            code="VAR-REFUND-BALANCE",
            name="退款到余额（客户定制）",
            base_atom_version_id=refund_version,
            variant_kind="customer",
            delta={
                "modified": {
                    "statement": {
                        "from": "原路退回",
                        "to": "退款退到平台余额，可用于二次消费",
                    }
                },
                "added": {"rules": ["余额退款需财务审核"]},
                "estimate_delta": {"backend": 5},
            },
            rationale="客户要求资金留存，示例变种",
        ),
    )
