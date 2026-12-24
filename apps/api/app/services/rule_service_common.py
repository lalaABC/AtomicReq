from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, select

from app.core.errors import not_found
from app.models import BusinessRule, BusinessRuleVersion
from app.schemas.rule import RuleCreate, RuleUpdate
from app.services.common import canonical_hash

RULE_CONTENT_FIELDS = (
    "statement",
    "parameter_schema",
    "default_params",
    "applies_to_type",
    "applies_to_id",
    "severity",
    "examples",
)
RULE_IDENTITY_FIELDS = ("name", "rule_type", "scope", "description", "owner_team", "status")
PUBLISHED_RULE_VERSION = "published"


def _version_payload(rule: BusinessRule, payload: RuleCreate | RuleUpdate) -> dict[str, Any]:
    data = payload.model_dump()
    result = {}
    for field in RULE_CONTENT_FIELDS:
        if field in data and data[field] is not None:
            result[field] = data[field]
        else:
            result[field] = getattr(rule, field, None)
    return result


def create_rule_version(
    session: Session,
    rule: BusinessRule,
    *,
    semver: str,
    content: dict[str, Any],
    published_by: str | None = None,
) -> BusinessRuleVersion:
    supersedes = None
    if rule.current_version_id:
        supersedes = session.get(BusinessRuleVersion, rule.current_version_id)
    version = BusinessRuleVersion(
        tenant_id=rule.tenant_id,
        rule_id=rule.id,
        semver=semver,
        status=PUBLISHED_RULE_VERSION,
        **content,
        content_hash=canonical_hash({"rule_id": rule.id, "semver": semver, **content}),
        supersedes_id=supersedes.id if supersedes else None,
        published_at=datetime.now(UTC),
        published_by=published_by,
    )
    session.add(version)
    session.flush()
    rule.current_version_id = version.id
    session.add(rule)
    return version


def get_rule(session: Session, tenant_id: str, rule_id: str) -> BusinessRule:
    rule = session.get(BusinessRule, rule_id)
    if rule is None or rule.tenant_id != tenant_id:
        raise not_found("business_rule", rule_id)
    return rule


def get_rule_by_code(session: Session, tenant_id: str, code: str) -> BusinessRule | None:
    return session.exec(
        select(BusinessRule).where(BusinessRule.tenant_id == tenant_id, BusinessRule.code == code)
    ).first()
