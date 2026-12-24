from collections import Counter
from typing import Any

from sqlmodel import Session, col, select

from app.core.errors import not_found
from app.models import (
    Atom,
    AtomCapabilityBinding,
    AtomFamily,
    AtomVersion,
    Baseline,
    BaselineItem,
    CapabilityTemplate,
    Project,
    ProjectRequirement,
)


def atom_usage(session: Session, atom_id: str, tenant_id: str) -> dict[str, Any]:
    """Reverse traceability for one atom definition.

    Definition home (who maintains it) vs references (who uses it) are two
    separate dimensions: ``atom.module_id`` is governance, while each
    ``project_requirement`` row records the usage context (project x module x
    role x terminal x version x variant x capability template).
    """
    atom = session.get(Atom, atom_id)
    if atom is None or atom.tenant_id != tenant_id:
        raise not_found("atom", atom_id)

    home = session.get(AtomFamily, atom.module_id) if atom.module_id else None

    requirement_rows = session.exec(
        select(ProjectRequirement, Project, AtomVersion)
        .join(Project, col(Project.id) == col(ProjectRequirement.project_id))
        .join(AtomVersion, col(AtomVersion.id) == col(ProjectRequirement.atom_version_id))
        .where(
            ProjectRequirement.tenant_id == tenant_id,
            AtomVersion.atom_id == atom.id,
        )
        .order_by(Project.code, ProjectRequirement.code)
    ).all()

    baseline_rows = session.exec(
        select(BaselineItem, Baseline, Project, AtomVersion)
        .join(Baseline, col(Baseline.id) == col(BaselineItem.baseline_id))
        .join(Project, col(Project.id) == col(BaselineItem.project_id))
        .outerjoin(AtomVersion, col(AtomVersion.id) == col(BaselineItem.atom_version_id))
        .where(
            BaselineItem.tenant_id == tenant_id,
            BaselineItem.atom_id == atom.id,
        )
        .order_by(col(Baseline.created_at).desc())
    ).all()

    version_stats: dict[str, dict[str, Any]] = {}
    project_ids: set[str] = set()
    role_breakdown: Counter[str] = Counter()
    terminal_breakdown: Counter[str] = Counter()
    module_breakdown: Counter[str] = Counter()
    projects: list[dict[str, Any]] = []
    for requirement, project, version in requirement_rows:
        project_ids.add(project.id)
        stats = version_stats.setdefault(
            version.id,
            {
                "atom_version_id": version.id,
                "semver": version.semver,
                "requirement_count": 0,
                "project_ids": set(),
                "baseline_count": 0,
            },
        )
        stats["requirement_count"] += 1
        stats["project_ids"].add(project.id)

        usage_module = (
            session.get(AtomFamily, requirement.module_id) if requirement.module_id else None
        )
        template = (
            session.get(CapabilityTemplate, requirement.capability_template_id)
            if requirement.capability_template_id
            else None
        )
        if requirement.role:
            role_breakdown[requirement.role] += 1
        if requirement.terminal:
            terminal_breakdown[requirement.terminal] += 1
        module_breakdown[usage_module.name if usage_module else "未归属模块"] += 1
        projects.append(
            {
                "project_id": project.id,
                "project_code": project.code,
                "project_name": project.name,
                "requirement_id": requirement.id,
                "requirement_code": requirement.code,
                "requirement_name": requirement.name,
                "atom_version_id": version.id,
                "semver": version.semver,
                "variant_config": requirement.variant_config,
                "status": requirement.status,
                "priority": requirement.priority,
                "role": requirement.role,
                "terminal": requirement.terminal,
                # 引用侧上下文：项目里归哪个模块（使用侧），不是归属域。
                "module_id": requirement.module_id,
                "module_name": usage_module.name if usage_module else None,
                "source": requirement.source,
                "capability_template_id": requirement.capability_template_id,
                "capability_template_code": template.code if template else None,
                "capability_template_version_id": requirement.capability_template_version_id,
            }
        )

    baselines: list[dict[str, Any]] = []
    baseline_ids: set[str] = set()
    for item, baseline, project, version in baseline_rows:
        baseline_ids.add(baseline.id)
        if version is not None:
            stats = version_stats.setdefault(
                version.id,
                {
                    "atom_version_id": version.id,
                    "semver": version.semver,
                    "requirement_count": 0,
                    "project_ids": set(),
                    "baseline_count": 0,
                },
            )
            stats["baseline_count"] += 1
        baselines.append(
            {
                "baseline_id": baseline.id,
                "project_id": project.id,
                "project_code": project.code,
                "project_name": project.name,
                "kind": baseline.kind,
                "version": baseline.version,
                "atom_version_id": item.atom_version_id,
                "semver": version.semver if version else None,
            }
        )

    bindings = session.exec(
        select(AtomCapabilityBinding, CapabilityTemplate)
        .join(
            CapabilityTemplate,
            col(CapabilityTemplate.id) == col(AtomCapabilityBinding.template_id),
        )
        .where(
            AtomCapabilityBinding.tenant_id == tenant_id,
            AtomCapabilityBinding.atom_id == atom.id,
        )
        .order_by(
            col(AtomCapabilityBinding.is_primary).desc(),
            col(AtomCapabilityBinding.confidence).desc(),
        )
    ).all()
    capability_bindings = [
        {
            "binding_id": binding.id,
            "template_id": template.id,
            "template_code": template.code,
            "template_name": template.name,
            "template_version_id": binding.template_version_id,
            "object_type": binding.object_type,
            "is_primary": binding.is_primary,
            "confidence": binding.confidence,
            "status": binding.status,
            "review_status": binding.review_status,
        }
        for binding, template in bindings
    ]

    versions = []
    for stats in version_stats.values():
        versions.append(
            {
                "atom_version_id": stats["atom_version_id"],
                "semver": stats["semver"],
                "requirement_count": stats["requirement_count"],
                "project_count": len(stats["project_ids"]),
                "baseline_count": stats["baseline_count"],
            }
        )
    versions.sort(key=lambda item: item["semver"])

    frozen_baseline_ids = {row[1].id for row in baseline_rows}
    return {
        "atom_id": atom.id,
        "code": atom.code,
        "name": atom.name,
        # 归属域（治理）：谁维护/谁审批，不限制引用。
        "home_module_id": atom.module_id,
        "home_module_name": home.name if home else None,
        "requirement_count": len(requirement_rows),
        "project_count": len(project_ids),
        "baseline_count": len(baseline_ids),
        "frozen_baseline_count": len(frozen_baseline_ids),
        "versions": versions,
        "projects": projects,
        "baselines": baselines,
        "capability_bindings": capability_bindings,
        "breakdowns": {
            "roles": dict(role_breakdown.most_common()),
            "terminals": dict(terminal_breakdown.most_common()),
            "modules": dict(module_breakdown.most_common()),
        },
        "change_impact": {
            "reference_count": len(requirement_rows),
            "project_count": len(project_ids),
            "frozen_baseline_count": len(frozen_baseline_ids),
            "capability_binding_count": len(bindings),
            "versions_in_use": len(version_stats),
            "note": "定义变更前先看引用清单；被基线冻结的引用升级需走变更单。",
        },
    }
