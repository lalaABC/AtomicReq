from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.errors import not_found
from app.models import (
    AtomVersion,
    BusinessProcess,
    BusinessProcessStep,
    BusinessProcessVersion,
    CapabilityTemplate,
)
from app.schemas.process import ProcessStepCreate
from app.services.common import canonical_hash

PROCESS_CONTENT_FIELDS = ("description", "sla_policy", "steps")


def _step_payload(step: ProcessStepCreate) -> dict[str, Any]:
    return step.model_dump()


def _steps_hash(steps: list[dict[str, Any]]) -> str:
    return canonical_hash(sorted(steps, key=lambda item: item["seq"]))


def _validate_step_refs(session: Session, tenant_id: str, steps: list[ProcessStepCreate]) -> None:
    for step in steps:
        if step.capability_template_id:
            template = session.get(CapabilityTemplate, step.capability_template_id)
            if template is None or template.tenant_id != tenant_id:
                raise not_found("capability_template", step.capability_template_id)
        if step.atom_version_id:
            version = session.get(AtomVersion, step.atom_version_id)
            if version is None or version.tenant_id != tenant_id:
                raise not_found("atom_version", step.atom_version_id)


def create_process_version(
    session: Session,
    process: BusinessProcess,
    *,
    semver: str,
    description: str | None,
    sla_policy: str | None = None,
    steps: list[ProcessStepCreate],
    published_by: str | None = None,
) -> BusinessProcessVersion:
    supersedes = None
    if process.current_version_id:
        supersedes = session.get(BusinessProcessVersion, process.current_version_id)
    step_payloads = [_step_payload(step) for step in steps]
    version = BusinessProcessVersion(
        tenant_id=process.tenant_id,
        process_id=process.id,
        semver=semver,
        status="published",
        description=description,
        sla_policy=sla_policy,
        content_hash=canonical_hash(
            {
                "process_id": process.id,
                "semver": semver,
                "sla_policy": sla_policy,
                "steps": step_payloads,
            }
        ),
        supersedes_id=supersedes.id if supersedes else None,
        published_at=datetime.now(UTC),
        published_by=published_by,
    )
    session.add(version)
    session.flush()
    for step in steps:
        session.add(
            BusinessProcessStep(
                tenant_id=process.tenant_id,
                process_version_id=version.id,
                **step.model_dump(),
            )
        )
    process.current_version_id = version.id
    session.add(process)
    return version


def _process_dict(
    session: Session,
    process: BusinessProcess,
    *,
    include_steps: bool = False,
) -> dict[str, Any]:
    version = (
        session.get(BusinessProcessVersion, process.current_version_id)
        if process.current_version_id
        else None
    )
    payload = {
        "id": process.id,
        "code": process.code,
        "name": process.name,
        "module_id": process.module_id,
        "scope": process.scope,
        "status": process.status,
        "description": process.description,
        "sla_policy": version.sla_policy if version else None,
        "owner_team": process.owner_team,
        "current_version_id": process.current_version_id,
        "version": version.semver if version else None,
        "content_hash": version.content_hash if version else None,
        "created_at": process.created_at.isoformat() if process.created_at else None,
        "updated_at": process.updated_at.isoformat() if process.updated_at else None,
    }
    if include_steps and version is not None:
        steps = list(
            session.exec(
                select(BusinessProcessStep)
                .where(BusinessProcessStep.process_version_id == version.id)
                .order_by(col(BusinessProcessStep.seq))
            ).all()
        )
        payload["steps"] = [_step_dict(step) for step in steps]
    return payload


def _step_dict(step: BusinessProcessStep) -> dict[str, Any]:
    return {
        "id": step.id,
        "seq": step.seq,
        "step_key": step.step_key,
        "step_type": step.step_type,
        "atom_version_id": step.atom_version_id,
        "capability_template_id": step.capability_template_id,
        "role": step.role,
        "terminal": step.terminal,
        "condition": step.condition,
        "rule_refs": step.rule_refs,
        "inputs": step.inputs,
        "outputs": step.outputs,
        "optional": step.optional,
        "next_step_key": step.next_step_key,
        "reject_branch": step.reject_branch,
    }
