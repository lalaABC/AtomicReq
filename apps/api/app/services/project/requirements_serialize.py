"""项目需求项读模型：有效范围汇总与列表/详情字典序列化。"""

from __future__ import annotations

import re
from typing import Any

from sqlmodel import Session

from app.models import Atom, AtomVersion, ProjectRequirement
from app.services.common import estimate_total, normalize_acceptance, normalize_estimate

_TERM_SPLIT_RE = re.compile(r"[,，、/|;；]+")


def _clean_scope_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return ""


def _clean_scope_terms(value: Any) -> list[str]:
    if isinstance(value, str):
        return [part.strip() for part in _TERM_SPLIT_RE.split(value) if part.strip()]
    if isinstance(value, (list, tuple, set)):
        result: list[str] = []
        for item in value:
            result.extend(_clean_scope_terms(item))
        return list(dict.fromkeys(result))
    return []


def _scope_summary_from_values(
    description: Any,
    role: Any,
    terminal: Any,
    statement: Any,
    scope: Any,
) -> dict[str, Any]:
    scope_map = scope if isinstance(scope, dict) else {}
    effective_description = _clean_scope_text(description) or _clean_scope_text(statement)
    roles = _clean_scope_terms(role) or _clean_scope_terms(scope_map.get("roles"))
    terminals = _clean_scope_terms(terminal) or _clean_scope_terms(scope_map.get("terminals"))
    return {
        "description": effective_description or None,
        "roles": roles,
        "terminals": terminals,
    }


def requirement_scope_summary(row: dict[str, Any]) -> dict[str, Any]:
    """Read-only effective scope; project values win, pinned version values fill gaps.

    The summary is derived for list views and never written back to the real
    description/role/terminal override fields.
    """
    version = row.get("atom_version")
    version_map = version if isinstance(version, dict) else {}
    return _scope_summary_from_values(
        row.get("description"),
        row.get("role"),
        row.get("terminal"),
        version_map.get("statement"),
        version_map.get("scope"),
    )


def _requirement_dict(
    requirement: ProjectRequirement, session: Session, tenant_id: str
) -> dict[str, Any]:
    version = (
        session.get(AtomVersion, requirement.atom_version_id)
        if requirement.atom_version_id
        else None
    )
    if version is not None and version.tenant_id != tenant_id:
        version = None
    atom = session.get(Atom, version.atom_id) if version else None
    if atom is not None and atom.tenant_id != tenant_id:
        atom = None
    effective_scope = _scope_summary_from_values(
        requirement.description,
        requirement.role,
        requirement.terminal,
        version.statement if version is not None else None,
        version.scope if version is not None else None,
    )
    return {
        "id": requirement.id,
        "code": requirement.code,
        "name": requirement.name,
        "origin": requirement.origin,
        "custom_module_path": requirement.custom_module_path,
        "description": requirement.description,
        "effective_scope": effective_scope,
        "atom_id": atom.id if atom else None,
        "atom_code": atom.code if atom else None,
        "atom_name": atom.name if atom else None,
        "module_path": requirement.custom_module_path or (atom.module_path if atom else None),
        "atom_version_id": requirement.atom_version_id,
        "semver": version.semver if version else None,
        "derived_variant_id": requirement.derived_variant_id,
        "variant_config": requirement.variant_config,
        "status": requirement.status,
        "priority": requirement.priority,
        "role": requirement.role,
        "terminal": requirement.terminal,
        "layer": requirement.layer,
        "page_name": requirement.page_name,
        "backend_dependencies": requirement.backend_dependencies,
        "project_rules": requirement.project_rules,
        "exclusions": requirement.exclusions,
        "acceptance_overrides": normalize_acceptance(requirement.acceptance_overrides),
        "estimate": normalize_estimate(requirement.estimate),
        "estimate_total": estimate_total(requirement.estimate),
        "auto_added": requirement.auto_added,
        "source_requirement_id": requirement.source_requirement_id,
        "dependency_id": requirement.dependency_id,
        "capability_template_id": requirement.capability_template_id,
        "capability_template_version_id": requirement.capability_template_version_id,
        "module_id": requirement.module_id,
        "assembly_run_id": requirement.assembly_run_id,
        "assembly_candidate_id": requirement.assembly_candidate_id,
        "process_refs": requirement.process_refs,
        "source": requirement.source,
    }
