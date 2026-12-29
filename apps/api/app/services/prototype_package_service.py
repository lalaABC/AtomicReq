"""把 AtomicReq 项目装配成 `prototype-package/1`。

这是「需求 → 原型」的契约边界：上游只暴露结构化字段，原型生成器不需要
再理解一遍自然语言。装配包保持确定性（同样的项目数据 → 同样的 JSON）。
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.models import (
    Atom,
    AtomFamily,
    AtomVersion,
    BusinessProcess,
    BusinessRule,
    DocumentManifest,
    DocumentTemplate,
    DocumentVersion,
    Project,
    ProjectProcessConfig,
    ProjectRequirement,
    ProjectRuleConfig,
)
from app.services import project_service

SCHEMA = "prototype-package/1"


def _text(value: Any) -> str:
    return str(value or "").strip()


def _strings(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _module_name(
    module: AtomFamily | None,
    atom: Atom | None,
    custom_module_path: str | None = None,
) -> str:
    if module is not None and module.name:
        return module.name
    if atom is not None and atom.module_path:
        return atom.module_path.split("/")[0].strip() or "未分类"
    if custom_module_path and custom_module_path.strip():
        return custom_module_path.split("/")[0].strip() or "未分类"
    return "未分类"


def _rule_names(session: Session, tenant_id: str, project_id: str) -> list[dict[str, Any]]:
    configs = session.exec(
        select(ProjectRuleConfig).where(
            ProjectRuleConfig.tenant_id == tenant_id,
            ProjectRuleConfig.project_id == project_id,
            ProjectRuleConfig.enabled == True,  # noqa: E712
        )
    ).all()
    result = []
    for config in configs:
        rule = session.get(BusinessRule, config.rule_id)
        if rule is None or rule.tenant_id != tenant_id:
            continue
        result.append(
            {
                "code": rule.code,
                "name": rule.name,
                "params": config.params or {},
                "note": config.note or "",
            }
        )
    return sorted(result, key=lambda item: item["code"])


def _process_names(session: Session, tenant_id: str, project_id: str) -> list[dict[str, Any]]:
    configs = session.exec(
        select(ProjectProcessConfig).where(
            ProjectProcessConfig.tenant_id == tenant_id,
            ProjectProcessConfig.project_id == project_id,
            ProjectProcessConfig.enabled == True,  # noqa: E712
        )
    ).all()
    result = []
    for config in configs:
        process = session.get(BusinessProcess, config.process_id)
        if process is None or process.tenant_id != tenant_id:
            continue
        result.append(
            {
                "code": process.code,
                "name": process.name,
                "params": config.params or {},
                "note": config.note or "",
            }
        )
    return sorted(result, key=lambda item: item["code"])


def _documents(session: Session, tenant_id: str, project_id: str) -> list[dict[str, Any]]:
    manifests = session.exec(
        select(DocumentManifest).where(
            DocumentManifest.tenant_id == tenant_id,
            DocumentManifest.project_id == project_id,
        )
    ).all()
    result = []
    for manifest in sorted(manifests, key=lambda item: item.created_at):
        template = session.get(DocumentTemplate, manifest.template_id)
        latest = session.exec(
            select(DocumentVersion)
            .where(
                DocumentVersion.manifest_id == manifest.id,
                DocumentVersion.tenant_id == tenant_id,
            )
            .order_by(col(DocumentVersion.created_at).desc())
        ).first()
        result.append(
            {
                "manifestId": manifest.id,
                "templateKey": template.key if template else "",
                "templateName": template.name if template else "",
                "version": latest.content_version if latest else "",
                "status": latest.status if latest else manifest.status,
            }
        )
    return result


def build_package(session: Session, project_id: str, tenant_id: str) -> dict[str, Any]:
    project: Project = project_service.require_project(session, project_id, tenant_id)

    requirements = session.exec(
        select(ProjectRequirement)
        .where(
            ProjectRequirement.tenant_id == tenant_id,
            ProjectRequirement.project_id == project_id,
            ProjectRequirement.status == "included",
        )
        .order_by(ProjectRequirement.code)
    ).all()

    modules: dict[str, dict[str, Any]] = {}
    payload_requirements: list[dict[str, Any]] = []

    for requirement in requirements:
        version = (
            session.get(AtomVersion, requirement.atom_version_id)
            if requirement.atom_version_id
            else None
        )
        if requirement.atom_version_id is not None and (
            version is None or version.tenant_id != tenant_id
        ):
            continue
        atom = session.get(Atom, version.atom_id) if version else None
        module = None
        if requirement.module_id:
            module = session.get(AtomFamily, requirement.module_id)
        elif atom is not None and atom.module_id:
            module = session.get(AtomFamily, atom.module_id)

        module_name = _module_name(module, atom, requirement.custom_module_path)
        modules.setdefault(
            module_name,
            {
                "id": module.id if module is not None else module_name,
                "code": module.code if module is not None else module_name,
                "name": module_name,
                "sortOrder": module.sort_order if module is not None else 0,
            },
        )

        content = version.content if version and isinstance(version.content, dict) else {}
        scope = version.scope if version and isinstance(version.scope, dict) else {}
        fields = _strings(content.get("fields")) or _strings(content.get("data"))
        actions = _strings(content.get("actions"))
        states = _strings(content.get("states"))
        if not actions:
            if atom is not None and atom.name:
                actions = [atom.name]
            elif requirement.name:
                actions = [requirement.name]
        if not states and version and version.acceptance:
            states = []

        statement = (
            (version.statement if version else None) or requirement.description or requirement.name
        )
        version_rules = _strings(version.rules) if version else []
        acceptance = (
            requirement.acceptance_overrides or (version.acceptance if version else None) or []
        )

        payload_requirements.append(
            {
                "code": requirement.code,
                "name": requirement.name,
                "origin": requirement.origin,
                "moduleId": module.id if module is not None else module_name,
                "moduleName": module_name,
                "terminal": requirement.terminal
                or "、".join(_strings(scope.get("terminals")))
                or "admin",
                "role": requirement.role or "、".join(_strings(scope.get("roles"))),
                "priority": requirement.priority,
                "statement": statement,
                "fields": fields,
                "actions": actions,
                "states": states,
                "rules": list(dict.fromkeys(_strings(requirement.project_rules) + version_rules)),
                "acceptance": acceptance,
            }
        )

    module_list = sorted(
        modules.values(), key=lambda item: (int(item.get("sortOrder") or 0), item["name"])
    )

    return {
        "schema": SCHEMA,
        "project": {"id": project.id, "code": project.code, "name": project.name},
        "modules": module_list,
        "requirements": payload_requirements,
        "rules": _rule_names(session, tenant_id, project_id),
        "processes": _process_names(session, tenant_id, project_id),
        "documents": _documents(session, tenant_id, project_id),
    }


def build_compact_context(session: Session, project_id: str, tenant_id: str) -> dict[str, Any]:
    """提炼紧凑版项目结构化需求上下文，自动注入 generate run 供 AI 写高保真原型。"""
    pkg = build_package(session, project_id, tenant_id)
    project = session.get(Project, project_id)
    return {
        "schema": pkg.get("schema") or SCHEMA,
        "industry": (project.industry if project else None) or "",
        "endpoints": [str(x).strip() for x in (project.endpoints or []) if str(x).strip()]
        if project
        else [],
        "modules": [m.get("name") for m in (pkg.get("modules") or [])[:30] if m.get("name")],
        "requirements": [
            {
                "name": r.get("name"),
                "module": r.get("moduleName"),
                "terminal": r.get("terminal"),
                "role": r.get("role"),
                "fields": (r.get("fields") or [])[:12],
                "actions": (r.get("actions") or [])[:8],
                "states": (r.get("states") or [])[:8],
                "rules": (r.get("rules") or [])[:4],
            }
            for r in (pkg.get("requirements") or [])[:80]
        ],
        "rules": [
            {"code": r.get("code"), "name": r.get("name"), "params": r.get("params")}
            for r in (pkg.get("rules") or [])[:30]
        ],
        "processes": [
            {"code": p.get("code"), "name": p.get("name")}
            for p in (pkg.get("processes") or [])[:20]
        ],
        "documents": [
            {"name": d.get("name"), "kind": d.get("kind")}
            for d in (pkg.get("documents") or [])[:10]
            if isinstance(d, dict) and d.get("name")
        ],
    }
