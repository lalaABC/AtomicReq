from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.models import BusinessRule, BusinessRuleBinding, BusinessRuleVersion


def _rule_dict(
    session: Session,
    rule: BusinessRule,
    *,
    include_versions: bool = False,
) -> dict[str, Any]:
    version = (
        session.get(BusinessRuleVersion, rule.current_version_id)
        if rule.current_version_id
        else None
    )
    payload = {
        "id": rule.id,
        "code": rule.code,
        "name": rule.name,
        "rule_type": rule.rule_type,
        "scope": rule.scope,
        "status": rule.status,
        "description": rule.description,
        "owner_team": rule.owner_team,
        "current_version_id": rule.current_version_id,
        "version": version.semver if version else None,
        "statement": version.statement if version else None,
        "parameter_schema": version.parameter_schema if version else {},
        "default_params": version.default_params if version else {},
        "applies_to_type": version.applies_to_type if version else None,
        "applies_to_id": version.applies_to_id if version else None,
        "severity": version.severity if version else None,
        "examples": version.examples if version else [],
        "created_at": rule.created_at.isoformat() if rule.created_at else None,
        "updated_at": rule.updated_at.isoformat() if rule.updated_at else None,
    }
    if include_versions:
        versions = list(
            session.exec(
                select(BusinessRuleVersion)
                .where(BusinessRuleVersion.rule_id == rule.id)
                .order_by(col(BusinessRuleVersion.created_at).desc())
            ).all()
        )
        payload["versions"] = [
            {
                "id": row.id,
                "semver": row.semver,
                "status": row.status,
                "content_hash": row.content_hash,
                "published_at": row.published_at.isoformat() if row.published_at else None,
            }
            for row in versions
        ]
        version_ids = [row.id for row in versions] or [""]
        bindings = list(
            session.exec(
                select(BusinessRuleBinding).where(
                    col(BusinessRuleBinding.rule_version_id).in_(version_ids)
                )
            ).all()
        )
        payload["bindings"] = [_binding_dict(row) for row in bindings]
    return payload


def _binding_dict(binding: BusinessRuleBinding) -> dict[str, Any]:
    return {
        "id": binding.id,
        "rule_version_id": binding.rule_version_id,
        "target_type": binding.target_type,
        "target_id": binding.target_id,
        "condition": binding.condition,
        "priority": binding.priority,
        "required": binding.required,
    }
