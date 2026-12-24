from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.errors import bad_request, conflict, not_found
from app.models import BusinessRule, BusinessRuleBinding, BusinessRuleVersion
from app.schemas.rule import RuleBindingCreate
from app.services.rule_service_common import get_rule
from app.services.rule_targets import _validate_target as _validate_target


def list_rule_bindings(session: Session, tenant_id: str, rule_id: str) -> list[BusinessRuleBinding]:
    version_ids = list(
        session.exec(
            select(BusinessRuleVersion.id).where(
                BusinessRuleVersion.tenant_id == tenant_id,
                BusinessRuleVersion.rule_id == rule_id,
            )
        ).all()
    )
    if not version_ids:
        return []
    return list(
        session.exec(
            select(BusinessRuleBinding)
            .where(col(BusinessRuleBinding.rule_version_id).in_(version_ids))
            .order_by(col(BusinessRuleBinding.priority).desc())
        ).all()
    )


def add_binding(
    session: Session, tenant_id: str, rule_id: str, payload: RuleBindingCreate
) -> BusinessRuleBinding:
    rule = get_rule(session, tenant_id, rule_id)
    version_id = payload.rule_version_id or rule.current_version_id
    if not version_id:
        raise bad_request("RULE_VERSION_REQUIRED", "Rule has no current version")
    version = session.get(BusinessRuleVersion, version_id)
    if version is None or version.tenant_id != tenant_id or version.rule_id != rule.id:
        raise not_found("business_rule_version", version_id)
    _validate_target(session, tenant_id, payload.target_type, payload.target_id)
    existing = session.exec(
        select(BusinessRuleBinding).where(
            BusinessRuleBinding.rule_version_id == version_id,
            BusinessRuleBinding.target_type == payload.target_type,
            BusinessRuleBinding.target_id == payload.target_id,
        )
    ).first()
    if existing is not None:
        raise conflict("RULE_BINDING_EXISTS", "Rule binding already exists")
    binding = BusinessRuleBinding(
        tenant_id=tenant_id,
        rule_version_id=version_id,
        target_type=payload.target_type,
        target_id=payload.target_id,
        condition=payload.condition,
        priority=payload.priority,
        required=payload.required,
    )
    session.add(binding)
    session.commit()
    session.refresh(binding)
    return binding


def rules_for_target(
    session: Session,
    tenant_id: str,
    *,
    target_type: str,
    target_id: str,
    module_id: str | None = None,
) -> list[dict[str, Any]]:
    """Rules bound to the target, its module, or globally applicable rules."""
    rule_join = col(BusinessRuleVersion.id) == BusinessRuleBinding.rule_version_id
    direct = session.exec(
        select(BusinessRuleBinding, BusinessRuleVersion, BusinessRule)
        .join(BusinessRuleVersion, rule_join)
        .join(BusinessRule, col(BusinessRule.id) == BusinessRuleVersion.rule_id)
        .where(
            BusinessRule.tenant_id == tenant_id,
            BusinessRuleBinding.tenant_id == tenant_id,
            BusinessRuleBinding.target_type == target_type,
            BusinessRuleBinding.target_id == target_id,
            BusinessRule.status == "active",
        )
        .order_by(col(BusinessRuleBinding.priority).desc(), BusinessRule.code)
    ).all()
    targets = list(direct)
    if module_id:
        module_rules = session.exec(
            select(BusinessRuleBinding, BusinessRuleVersion, BusinessRule)
            .join(BusinessRuleVersion, rule_join)
            .join(BusinessRule, col(BusinessRule.id) == BusinessRuleVersion.rule_id)
            .where(
                BusinessRule.tenant_id == tenant_id,
                BusinessRuleBinding.tenant_id == tenant_id,
                BusinessRuleBinding.target_type == "module",
                BusinessRuleBinding.target_id == module_id,
                BusinessRule.status == "active",
            )
            .order_by(col(BusinessRuleBinding.priority).desc(), BusinessRule.code)
        ).all()
        targets.extend(module_rules)

    bound_ids = {rule.id for _, _, rule in targets}
    global_rules = session.exec(
        select(BusinessRule)
        .where(
            BusinessRule.tenant_id == tenant_id,
            BusinessRule.status == "active",
            BusinessRule.scope == "universal",
        )
        .order_by(BusinessRule.code)
    ).all()
    global_ids_with_binding = set(
        session.exec(
            select(BusinessRuleVersion.rule_id)
            .join(
                BusinessRuleBinding,
                col(BusinessRuleBinding.rule_version_id) == col(BusinessRuleVersion.id),
            )
            .where(BusinessRuleVersion.tenant_id == tenant_id)
        ).all()
    )

    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for binding, version, rule in targets:
        if rule.id in seen:
            continue
        seen.add(rule.id)
        result.append(_applicable_rule(rule, version, binding=binding))
    for rule in global_rules:
        if rule.id in seen or rule.id in bound_ids or rule.id in global_ids_with_binding:
            continue
        version = (
            session.get(BusinessRuleVersion, rule.current_version_id)
            if rule.current_version_id
            else None
        )
        if version is not None:
            result.append(_applicable_rule(rule, version))
    return result


def _applicable_rule(
    rule: BusinessRule,
    version: BusinessRuleVersion,
    *,
    binding: BusinessRuleBinding | None = None,
) -> dict[str, Any]:
    return {
        "rule_id": rule.id,
        "code": rule.code,
        "name": rule.name,
        "rule_type": rule.rule_type,
        "scope": rule.scope,
        "severity": version.severity,
        "statement": version.statement,
        "parameter_schema": version.parameter_schema,
        "default_params": version.default_params,
        "rule_version_id": version.id,
        "semver": version.semver,
        "binding_id": binding.id if binding else None,
        "target_type": binding.target_type if binding else None,
        "target_id": binding.target_id if binding else None,
        "condition": binding.condition if binding else None,
        "priority": binding.priority if binding else 0,
        "required": binding.required if binding else False,
        "source": "binding" if binding else "universal",
    }
