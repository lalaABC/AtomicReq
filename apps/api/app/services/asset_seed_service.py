from __future__ import annotations

from collections import Counter

from sqlmodel import Session, select

from app.models import (
    AtomFamily,
    BusinessProcess,
    BusinessRule,
    BusinessRuleBinding,
    CapabilityTemplate,
)
from app.schemas.process import ProcessStepCreate
from app.services.asset_seed_service_default_processes import DEFAULT_PROCESSES
from app.services.asset_seed_service_default_rules import DEFAULT_RULES
from app.services.process_versioning import create_process_version
from app.services.rule_service_common import create_rule_version


def ensure_default_rules(session: Session, tenant_id: str, actor_id: str = "seed") -> dict:
    templates = {
        row.code: row
        for row in session.exec(
            select(CapabilityTemplate).where(CapabilityTemplate.tenant_id == tenant_id)
        ).all()
    }
    stats: Counter[str] = Counter()
    for item in DEFAULT_RULES:
        existing = session.exec(
            select(BusinessRule).where(
                BusinessRule.tenant_id == tenant_id,
                BusinessRule.code == item["code"],
            )
        ).first()
        if existing is not None:
            stats["existing"] += 1
            continue
        rule = BusinessRule(
            tenant_id=tenant_id,
            code=item["code"],
            name=item["name"],
            rule_type=item["rule_type"],
            scope="universal",
            status="active",
        )
        session.add(rule)
        session.flush()
        content = {
            "statement": item["statement"],
            "parameter_schema": item["parameter_schema"],
            "default_params": item["default_params"],
            "applies_to_type": "capability_template" if item["templates"] else None,
            "applies_to_id": None,
            "severity": item["severity"],
            "examples": [],
        }
        version = create_rule_version(
            session,
            rule,
            semver="1.0.0",
            content=content,
            published_by=actor_id,
        )
        for template_code in item["templates"]:
            template = templates.get(template_code)
            if template is None:
                stats["missing_template"] += 1
                continue
            session.add(
                BusinessRuleBinding(
                    tenant_id=tenant_id,
                    rule_version_id=version.id,
                    target_type="capability_template",
                    target_id=template.id,
                    priority=10,
                    required=True,
                )
            )
            stats["bindings_created"] += 1
        stats["rules_created"] += 1
    session.commit()
    return dict(stats)


def ensure_default_processes(session: Session, tenant_id: str, actor_id: str = "seed") -> dict:
    templates = {
        row.code: row
        for row in session.exec(
            select(CapabilityTemplate).where(CapabilityTemplate.tenant_id == tenant_id)
        ).all()
    }
    modules = {
        row.code: row
        for row in session.exec(select(AtomFamily).where(AtomFamily.tenant_id == tenant_id)).all()
    }
    stats: Counter[str] = Counter()
    for item in DEFAULT_PROCESSES:
        existing = session.exec(
            select(BusinessProcess).where(
                BusinessProcess.tenant_id == tenant_id,
                BusinessProcess.code == item["code"],
            )
        ).first()
        if existing is not None:
            stats["existing"] += 1
            continue
        module = modules.get(item["module_code"])
        process = BusinessProcess(
            tenant_id=tenant_id,
            code=item["code"],
            name=item["name"],
            module_id=module.id if module else None,
            scope="universal",
            status="active",
            description=item["description"],
        )
        session.add(process)
        session.flush()
        steps = []
        for raw in item["steps"]:
            template = templates.get(raw.get("template", ""))
            steps.append(
                ProcessStepCreate(
                    seq=raw["seq"],
                    step_key=raw["step_key"],
                    step_type=raw["step_type"],
                    capability_template_id=template.id if template else None,
                    role=raw.get("role"),
                    terminal=raw.get("terminal"),
                    rule_refs=raw.get("rule_refs", []),
                    optional=raw.get("optional", False),
                )
            )
        create_process_version(
            session,
            process,
            semver="1.0.0",
            description=item["description"],
            steps=steps,
            published_by=actor_id,
        )
        stats["processes_created"] += 1
    session.commit()
    return dict(stats)
