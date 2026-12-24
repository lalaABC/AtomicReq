from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.errors import bad_request, conflict, not_found
from app.models import BusinessRule, BusinessRuleVersion, Project, ProjectRuleConfig
from app.schemas.rule import RuleConfigUpsert
from app.services.rule_service_common import PUBLISHED_RULE_VERSION, get_rule


def upsert_project_rule_config(
    session: Session,
    tenant_id: str,
    project_id: str,
    payload: RuleConfigUpsert,
) -> ProjectRuleConfig:
    from app.services.project_service import ensure_editable

    ensure_editable(session, project_id, tenant_id)
    project = session.get(Project, project_id)
    if project is None or project.tenant_id != tenant_id:
        raise not_found("project", project_id)
    rule = get_rule(session, tenant_id, payload.rule_id)
    version_id = payload.rule_version_id or rule.current_version_id
    if not version_id:
        raise bad_request("RULE_VERSION_REQUIRED", "Rule has no current version")
    version = session.get(BusinessRuleVersion, version_id)
    if version is None or version.tenant_id != tenant_id or version.rule_id != rule.id:
        raise not_found("business_rule_version", version_id)
    if payload.enabled and version.status != PUBLISHED_RULE_VERSION:
        raise conflict("RULE_VERSION_NOT_PUBLISHED", "仅可启用已发布的规则版本")
    config = session.exec(
        select(ProjectRuleConfig).where(
            ProjectRuleConfig.project_id == project_id,
            ProjectRuleConfig.rule_id == rule.id,
        )
    ).first()
    if config is None:
        config = ProjectRuleConfig(
            tenant_id=tenant_id,
            project_id=project_id,
            rule_id=rule.id,
            rule_version_id=version_id,
            params=payload.params,
            enabled=payload.enabled,
            note=payload.note,
        )
    else:
        config.rule_version_id = version_id
        config.params = payload.params
        config.enabled = payload.enabled
        config.note = payload.note
        config.updated_at = datetime.now(UTC)
    session.add(config)
    session.commit()
    session.refresh(config)
    return config


def list_project_rule_configs(
    session: Session, tenant_id: str, project_id: str
) -> list[dict[str, Any]]:
    project = session.get(Project, project_id)
    if project is None or project.tenant_id != tenant_id:
        raise not_found("project", project_id)
    rows = list(
        session.exec(
            select(ProjectRuleConfig, BusinessRule)
            .join(BusinessRule, col(BusinessRule.id) == ProjectRuleConfig.rule_id)
            .where(ProjectRuleConfig.project_id == project_id)
            .order_by(BusinessRule.code)
        ).all()
    )
    return [
        {
            "id": config.id,
            "project_id": config.project_id,
            "rule_id": config.rule_id,
            "rule_code": rule.code,
            "rule_name": rule.name,
            "rule_version_id": config.rule_version_id,
            "params": config.params,
            "enabled": config.enabled,
            "note": config.note,
        }
        for config, rule in rows
    ]
