"""能力模板及其版本的增删改查与默认模板初始化。

从 capability_service 拆出（行数与职责治理）：模板本身和版本快照的读写。
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.core.errors import conflict, not_found
from app.models import AtomCapabilityBinding, CapabilityTemplate, CapabilityTemplateVersion
from app.schemas.capability import CapabilityTemplateCreate, CapabilityTemplateUpdate
from app.services.capability_default_templates_core import DEFAULT_TEMPLATES_CORE
from app.services.capability_default_templates_workflow import DEFAULT_TEMPLATES_WORKFLOW
from app.services.capability_matching import _normalize_action
from app.services.common import bump_semver, canonical_hash

DEFAULT_TEMPLATES: list[dict[str, Any]] = [
    *DEFAULT_TEMPLATES_CORE,
    *DEFAULT_TEMPLATES_WORKFLOW,
]
TEMPLATE_VERSION_FIELDS = (
    "object_schema",
    "role_schema",
    "terminal_schema",
    "config_schema",
    "default_config",
    "acceptance_template",
    "estimate_model",
    "rule_slots",
    "process_slots",
    "intent_patterns",
    "examples",
)


def _version_payload(template: CapabilityTemplate) -> dict[str, Any]:
    return {field: getattr(template, field) for field in TEMPLATE_VERSION_FIELDS}


def create_template_version(
    session: Session,
    template: CapabilityTemplate,
    *,
    semver: str | None = None,
    published_by: str | None = None,
) -> CapabilityTemplateVersion:
    """Create an immutable snapshot for the template's current definition."""
    semver = semver or template.version
    supersedes = None
    if template.current_version_id:
        supersedes = session.get(CapabilityTemplateVersion, template.current_version_id)
    version = CapabilityTemplateVersion(
        tenant_id=template.tenant_id,
        template_id=template.id,
        semver=semver,
        status="published",
        **_version_payload(template),
        content_hash=canonical_hash(
            {"template_id": template.id, "semver": semver, **_version_payload(template)}
        ),
        supersedes_id=supersedes.id if supersedes else None,
        published_at=datetime.now(UTC),
        published_by=published_by,
    )
    session.add(version)
    session.flush()
    template.version = semver
    template.current_version_id = version.id
    session.add(template)
    return version


def get_template_version(
    session: Session, tenant_id: str, version_id: str
) -> CapabilityTemplateVersion:
    version = session.get(CapabilityTemplateVersion, version_id)
    if version is None or version.tenant_id != tenant_id:
        raise not_found("capability_template_version", version_id)
    return version


def list_template_versions(
    session: Session, tenant_id: str, template_id: str
) -> list[CapabilityTemplateVersion]:
    get_template(session, tenant_id, template_id)
    return list(
        session.exec(
            select(CapabilityTemplateVersion)
            .where(
                CapabilityTemplateVersion.tenant_id == tenant_id,
                CapabilityTemplateVersion.template_id == template_id,
            )
            .order_by(col(CapabilityTemplateVersion.created_at).desc())
        ).all()
    )


def create_template(
    session: Session, tenant_id: str, payload: CapabilityTemplateCreate
) -> CapabilityTemplate:
    existing = session.exec(
        select(CapabilityTemplate).where(
            CapabilityTemplate.tenant_id == tenant_id,
            CapabilityTemplate.code == payload.code,
        )
    ).first()
    if existing is not None:
        raise conflict("CAPABILITY_TEMPLATE_CODE_EXISTS", f"Template exists: {payload.code}")
    template = CapabilityTemplate(tenant_id=tenant_id, **payload.model_dump())
    session.add(template)
    session.flush()
    create_template_version(session, template, semver=payload.version)
    session.commit()
    session.refresh(template)
    return template


def list_templates(
    session: Session,
    tenant_id: str,
    *,
    action: str | None = None,
    status: str | None = None,
    module: str | None = None,
) -> list[dict[str, Any]]:
    statement = select(CapabilityTemplate).where(CapabilityTemplate.tenant_id == tenant_id)
    normalized_action = _normalize_action(action)
    if normalized_action:
        statement = statement.where(CapabilityTemplate.action_key == normalized_action)
    if status:
        statement = statement.where(CapabilityTemplate.status == status)
    if module:
        statement = statement.where(col(CapabilityTemplate.module_path).contains(module))
    rows = session.exec(statement.order_by(CapabilityTemplate.name)).all()
    counts = dict(
        session.exec(
            select(AtomCapabilityBinding.template_id, func.count())
            .where(AtomCapabilityBinding.tenant_id == tenant_id)
            .group_by(AtomCapabilityBinding.template_id)
        ).all()
    )
    return [
        {
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "action_key": row.action_key,
            "category": row.category,
            "status": row.status,
            "version": row.version,
            "current_version_id": row.current_version_id,
            "module_path": row.module_path,
            "owner_team": row.owner_team,
            "binding_count": int(counts.get(row.id, 0)),
        }
        for row in rows
    ]


def get_template(session: Session, tenant_id: str, template_id: str) -> CapabilityTemplate:
    template = session.get(CapabilityTemplate, template_id)
    if template is None or template.tenant_id != tenant_id:
        raise not_found("capability_template", template_id)
    return template


def update_template(
    session: Session,
    tenant_id: str,
    template_id: str,
    payload: CapabilityTemplateUpdate,
) -> CapabilityTemplate:
    template = get_template(session, tenant_id, template_id)
    changes = payload.model_dump(exclude_unset=True)
    requested_version = changes.pop("version", None)
    versioned_changed = any(
        field in changes and changes[field] is not None for field in TEMPLATE_VERSION_FIELDS
    )
    for field, value in changes.items():
        if value is not None:
            setattr(template, field, value)
    if versioned_changed or requested_version:
        semver = requested_version or bump_semver(template.version, "patch")
        if semver == template.version:
            semver = bump_semver(template.version, "patch")
        create_template_version(session, template, semver=semver)
    session.add(template)
    session.commit()
    session.refresh(template)
    return template


def archive_template(session: Session, tenant_id: str, template_id: str) -> CapabilityTemplate:
    template = get_template(session, tenant_id, template_id)
    template.status = "archived"
    session.add(template)
    session.commit()
    session.refresh(template)
    return template


def ensure_default_templates(session: Session, tenant_id: str) -> Counter[str]:
    created: Counter[str] = Counter()
    for item in DEFAULT_TEMPLATES:
        existing = session.exec(
            select(CapabilityTemplate).where(
                CapabilityTemplate.tenant_id == tenant_id,
                CapabilityTemplate.code == item["code"],
            )
        ).first()
        if existing is not None:
            created["existing"] += 1
            if existing.current_version_id is None:
                create_template_version(session, existing, semver=existing.version)
                created["versions_created"] += 1
            continue
        payload = CapabilityTemplateCreate(
            **{
                **item,
                "status": "active",
                "version": "1.0.0",
            }
        )
        template = CapabilityTemplate(tenant_id=tenant_id, **payload.model_dump())
        session.add(template)
        session.flush()
        create_template_version(session, template, semver=payload.version)
        created["created"] += 1
        created["versions_created"] += 1
    session.commit()
    return created
