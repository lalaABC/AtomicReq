from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.core.errors import bad_request, conflict, not_found
from app.models import (
    AtomFamily,
    BusinessProcess,
    BusinessProcessStep,
    BusinessProcessVersion,
    Project,
    ProjectProcessConfig,
)
from app.schemas.process import (
    ProcessConfigUpsert,
    ProcessCreate,
    ProcessStepCreate,
    ProcessUpdate,
)
from app.services.common import bump_semver
from app.services.process_versioning import (
    _process_dict,
    _validate_step_refs,
    create_process_version,
)


def create_process(
    session: Session,
    tenant_id: str,
    payload: ProcessCreate,
    *,
    actor_id: str | None = None,
) -> BusinessProcess:
    existing = session.exec(
        select(BusinessProcess).where(
            BusinessProcess.tenant_id == tenant_id,
            BusinessProcess.code == payload.code,
        )
    ).first()
    if existing is not None:
        raise conflict("PROCESS_CODE_EXISTS", f"Process exists: {payload.code}")
    if payload.module_id:
        module = session.get(AtomFamily, payload.module_id)
        if module is None or module.tenant_id != tenant_id:
            raise not_found("atom_family", payload.module_id)
    _validate_step_refs(session, tenant_id, payload.steps)
    process = BusinessProcess(
        tenant_id=tenant_id,
        code=payload.code,
        name=payload.name,
        module_id=payload.module_id,
        scope=payload.scope,
        status=payload.status,
        description=payload.description,
        owner_team=payload.owner_team,
    )
    session.add(process)
    session.flush()
    create_process_version(
        session,
        process,
        semver=payload.version,
        description=payload.description,
        sla_policy=payload.sla_policy,
        steps=payload.steps,
        published_by=actor_id,
    )
    session.commit()
    session.refresh(process)
    return process


def get_process(session: Session, tenant_id: str, process_id: str) -> BusinessProcess:
    process = session.get(BusinessProcess, process_id)
    if process is None or process.tenant_id != tenant_id:
        raise not_found("business_process", process_id)
    return process


def list_processes(
    session: Session,
    tenant_id: str,
    *,
    q: str | None = None,
    module_id: str | None = None,
    status: str | None = None,
    include_archived: bool = False,
) -> list[dict[str, Any]]:
    statement = select(BusinessProcess).where(BusinessProcess.tenant_id == tenant_id)
    if q:
        pattern = f"%{q}%"
        statement = statement.where(
            (col(BusinessProcess.name).ilike(pattern)) | (col(BusinessProcess.code).ilike(pattern))
        )
    if module_id:
        statement = statement.where(BusinessProcess.module_id == module_id)
    if status:
        statement = statement.where(BusinessProcess.status == status)
    elif not include_archived:
        statement = statement.where(BusinessProcess.status != "archived")
    rows = list(session.exec(statement.order_by(BusinessProcess.code)).all())
    counts = dict(
        session.exec(
            select(
                BusinessProcessVersion.process_id,
                func.count(cast(Any, BusinessProcessStep.id)),
            )
            .join(
                BusinessProcessStep,
                col(BusinessProcessStep.process_version_id) == col(BusinessProcessVersion.id),
            )
            .where(BusinessProcessVersion.tenant_id == tenant_id)
            .group_by(BusinessProcessVersion.process_id)
        ).all()
    )
    result = []
    for row in rows:
        item = _process_dict(session, row)
        item["step_count"] = int(counts.get(row.id, 0))
        result.append(item)
    return result


def update_process(
    session: Session,
    tenant_id: str,
    process_id: str,
    payload: ProcessUpdate,
    *,
    actor_id: str | None = None,
) -> BusinessProcess:
    process = get_process(session, tenant_id, process_id)
    changes = payload.model_dump(exclude_unset=True)
    requested_version = changes.pop("version", None)
    changes.pop("steps", None)
    changes.pop("sla_policy", None)
    sla_policy_provided = "sla_policy" in payload.model_fields_set
    steps = payload.steps if "steps" in payload.model_fields_set else None
    content_changed = "description" in changes or sla_policy_provided or steps is not None
    if "module_id" in changes and changes["module_id"]:
        module = session.get(AtomFamily, changes["module_id"])
        if module is None or module.tenant_id != tenant_id:
            raise not_found("atom_family", changes["module_id"])
    for field, value in changes.items():
        if value is not None:
            setattr(process, field, value)
    process.updated_at = datetime.now(UTC)
    if content_changed or requested_version:
        current = (
            session.get(BusinessProcessVersion, process.current_version_id)
            if process.current_version_id
            else None
        )
        if steps is None and current is not None:
            existing_steps = list(
                session.exec(
                    select(BusinessProcessStep)
                    .where(BusinessProcessStep.process_version_id == current.id)
                    .order_by(col(BusinessProcessStep.seq))
                ).all()
            )
            steps = [
                ProcessStepCreate(
                    seq=row.seq,
                    step_key=row.step_key,
                    step_type=cast(Any, row.step_type),
                    atom_version_id=row.atom_version_id,
                    capability_template_id=row.capability_template_id,
                    role=row.role,
                    terminal=row.terminal,
                    condition=row.condition,
                    rule_refs=row.rule_refs,
                    inputs=row.inputs,
                    outputs=row.outputs,
                    optional=row.optional,
                    next_step_key=row.next_step_key,
                    reject_branch=row.reject_branch,
                )
                for row in existing_steps
            ]
        steps = steps or []
        _validate_step_refs(session, tenant_id, steps)
        semver = requested_version or bump_semver(current.semver if current else "1.0.0", "patch")
        next_sla_policy = (
            payload.sla_policy if sla_policy_provided else (current.sla_policy if current else None)
        )
        create_process_version(
            session,
            process,
            semver=semver,
            description=process.description,
            sla_policy=next_sla_policy,
            steps=steps,
            published_by=actor_id,
        )
    session.add(process)
    session.commit()
    session.refresh(process)
    return process


def processes_for_module(
    session: Session, tenant_id: str, module_id: str | None = None
) -> list[dict[str, Any]]:
    statement = select(BusinessProcess).where(
        BusinessProcess.tenant_id == tenant_id,
        BusinessProcess.status == "active",
    )
    if module_id:
        statement = statement.where(
            (col(BusinessProcess.module_id) == module_id) | col(BusinessProcess.module_id).is_(None)
        )
    rows = list(session.exec(statement.order_by(BusinessProcess.code)).all())
    return [_process_dict(session, row, include_steps=True) for row in rows]


def processes_for_template(
    session: Session,
    tenant_id: str,
    template_id: str,
    *,
    module_id: str | None = None,
) -> list[dict[str, Any]]:
    statement = (
        select(BusinessProcess)
        .join(
            BusinessProcessVersion,
            col(BusinessProcessVersion.process_id) == col(BusinessProcess.id),
        )
        .join(
            BusinessProcessStep,
            col(BusinessProcessStep.process_version_id) == col(BusinessProcessVersion.id),
        )
        .where(
            BusinessProcess.tenant_id == tenant_id,
            BusinessProcess.status == "active",
            BusinessProcessStep.capability_template_id == template_id,
        )
        .distinct()
    )
    if module_id:
        statement = statement.where(
            (col(BusinessProcess.module_id) == module_id) | col(BusinessProcess.module_id).is_(None)
        )
    rows = list(session.exec(statement.order_by(BusinessProcess.code)).all())
    return [_process_dict(session, row, include_steps=True) for row in rows]


def upsert_project_process_config(
    session: Session,
    tenant_id: str,
    project_id: str,
    payload: ProcessConfigUpsert,
) -> ProjectProcessConfig:
    from app.services.project_service import ensure_editable

    ensure_editable(session, project_id, tenant_id)
    project = session.get(Project, project_id)
    if project is None or project.tenant_id != tenant_id:
        raise not_found("project", project_id)
    process = get_process(session, tenant_id, payload.process_id)
    version_id = payload.process_version_id or process.current_version_id
    if not version_id:
        raise bad_request("PROCESS_VERSION_REQUIRED", "Process has no current version")
    version = session.get(BusinessProcessVersion, version_id)
    if version is None or version.tenant_id != tenant_id or version.process_id != process.id:
        raise not_found("business_process_version", version_id)
    config = session.exec(
        select(ProjectProcessConfig).where(
            ProjectProcessConfig.project_id == project_id,
            ProjectProcessConfig.process_id == process.id,
        )
    ).first()
    if config is None:
        config = ProjectProcessConfig(
            tenant_id=tenant_id,
            project_id=project_id,
            process_id=process.id,
            process_version_id=version_id,
            params=payload.params,
            enabled=payload.enabled,
            note=payload.note,
        )
    else:
        config.process_version_id = version_id
        config.params = payload.params
        config.enabled = payload.enabled
        config.note = payload.note
        config.updated_at = datetime.now(UTC)
    session.add(config)
    session.commit()
    session.refresh(config)
    return config


def list_project_process_configs(
    session: Session, tenant_id: str, project_id: str
) -> list[dict[str, Any]]:
    project = session.get(Project, project_id)
    if project is None or project.tenant_id != tenant_id:
        raise not_found("project", project_id)
    rows = list(
        session.exec(
            select(ProjectProcessConfig, BusinessProcess)
            .join(BusinessProcess, col(BusinessProcess.id) == col(ProjectProcessConfig.process_id))
            .where(ProjectProcessConfig.project_id == project_id)
            .order_by(BusinessProcess.code)
        ).all()
    )
    return [
        {
            "id": config.id,
            "project_id": config.project_id,
            "process_id": config.process_id,
            "process_code": process.code,
            "process_name": process.name,
            "process_version_id": config.process_version_id,
            "params": config.params,
            "enabled": config.enabled,
            "note": config.note,
        }
        for config, process in rows
    ]
