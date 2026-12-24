from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import func
from sqlmodel import Session, col, select

from app.core.errors import conflict
from app.models import (
    BusinessRule,
    BusinessRuleBinding,
    BusinessRuleVersion,
)
from app.schemas.rule import RuleCreate, RuleUpdate
from app.services.common import bump_semver
from app.services.rule_service_common import (
    RULE_CONTENT_FIELDS,
    RULE_IDENTITY_FIELDS,
    create_rule_version,
    get_rule,
)
from app.services.rule_service_payload import _rule_dict
from app.services.rule_targets import _validate_target as _validate_target


def create_rule(
    session: Session, tenant_id: str, payload: RuleCreate, *, actor_id: str | None = None
) -> BusinessRule:
    existing = session.exec(
        select(BusinessRule).where(
            BusinessRule.tenant_id == tenant_id, BusinessRule.code == payload.code
        )
    ).first()
    if existing is not None:
        raise conflict("RULE_CODE_EXISTS", f"Rule exists: {payload.code}")
    rule = BusinessRule(
        tenant_id=tenant_id,
        code=payload.code,
        name=payload.name,
        rule_type=payload.rule_type,
        scope=payload.scope,
        status=payload.status,
        description=payload.description,
        owner_team=payload.owner_team,
    )
    session.add(rule)
    session.flush()
    content = {
        "statement": payload.statement,
        "parameter_schema": payload.parameter_schema,
        "default_params": payload.default_params,
        "applies_to_type": payload.applies_to_type,
        "applies_to_id": payload.applies_to_id,
        "severity": payload.severity,
        "examples": payload.examples,
    }
    create_rule_version(
        session, rule, semver=payload.version, content=content, published_by=actor_id
    )
    session.commit()
    session.refresh(rule)
    return rule


def list_rules(
    session: Session,
    tenant_id: str,
    *,
    q: str | None = None,
    rule_type: str | None = None,
    scope: str | None = None,
    status: str | None = None,
    include_archived: bool = False,
) -> list[dict[str, Any]]:
    statement = select(BusinessRule).where(BusinessRule.tenant_id == tenant_id)
    if q:
        pattern = f"%{q}%"
        statement = statement.where(
            (col(BusinessRule.name).ilike(pattern)) | (col(BusinessRule.code).ilike(pattern))
        )
    if rule_type:
        statement = statement.where(BusinessRule.rule_type == rule_type)
    if scope:
        statement = statement.where(BusinessRule.scope == scope)
    if status:
        statement = statement.where(BusinessRule.status == status)
    elif not include_archived:
        statement = statement.where(BusinessRule.status != "archived")
    rows = list(session.exec(statement.order_by(BusinessRule.code)).all())
    counts = dict(
        session.exec(
            select(BusinessRuleVersion.rule_id, func.count(cast(Any, BusinessRuleBinding.id)))
            .join(
                BusinessRuleBinding,
                col(BusinessRuleBinding.rule_version_id) == col(BusinessRuleVersion.id),
            )
            .where(BusinessRuleVersion.tenant_id == tenant_id)
            .group_by(BusinessRuleVersion.rule_id)
        ).all()
    )
    result = []
    for row in rows:
        item = _rule_dict(session, row)
        item["binding_count"] = int(counts.get(row.id, 0))
        result.append(item)
    return result


def update_rule(
    session: Session,
    tenant_id: str,
    rule_id: str,
    payload: RuleUpdate,
    *,
    actor_id: str | None = None,
) -> BusinessRule:
    rule = get_rule(session, tenant_id, rule_id)
    changes = payload.model_dump(exclude_unset=True)
    requested_version = changes.pop("version", None)
    content_changed = any(
        field in changes and changes[field] is not None for field in RULE_CONTENT_FIELDS
    )
    for field in RULE_IDENTITY_FIELDS:
        if field in changes and changes[field] is not None:
            setattr(rule, field, changes[field])
    rule.updated_at = datetime.now(UTC)
    if content_changed or requested_version:
        current = (
            session.get(BusinessRuleVersion, rule.current_version_id)
            if rule.current_version_id
            else None
        )
        content = {
            field: (
                changes[field]
                if field in changes and changes[field] is not None
                else (getattr(current, field, None) if current else None)
            )
            for field in RULE_CONTENT_FIELDS
        }
        semver = requested_version or bump_semver(current.semver if current else "1.0.0", "patch")
        create_rule_version(
            session,
            rule,
            semver=semver,
            content=content,
            published_by=actor_id,
        )
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return rule
