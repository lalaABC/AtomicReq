"""从行业方案实例化项目：读取 L1 行业方案并展开其特性为项目需求项。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict
from app.models import AppUser, AtomVersion, Project, ProjectRequirement
from app.models.rbac import DATA_SCOPE_ALL, DATA_SCOPE_DEPARTMENT
from app.services.common import normalize_estimate

from .attributes import validate_project_links
from .creation import finalize_new_project
from .detail import get_project
from .lifecycle_validation import _normalize_department, _validate_project_stage


def create_project_from_solution(session: Session, actor: Actor, payload) -> dict[str, Any]:
    """Create a presale project and expand all active features from an L1 Industry Solution."""
    from app.services.asset_hierarchy_service_solutions import get_industry_solution

    solution = get_industry_solution(session, actor.tenant_id, payload.solution_id)

    existing = session.exec(
        select(Project).where(Project.tenant_id == actor.tenant_id, Project.code == payload.code)
    ).first()
    if existing:
        raise conflict("PROJECT_CODE_EXISTS", f"Project code already exists: {payload.code}")

    owner_id = payload.owner_id or actor.id
    validate_project_links(
        session,
        tenant_id=actor.tenant_id,
        customer_id=payload.customer_id,
        owner_id=payload.owner_id,
    )
    if actor.effective_data_scope == DATA_SCOPE_DEPARTMENT and not actor.department:
        raise bad_request(
            "DEPARTMENT_REQUIRED",
            "当前角色需要先配置部门/组，才能创建和查看本部门项目",
        )
    stage = _validate_project_stage(payload.stage)
    department = _normalize_department(payload.department)
    if actor.effective_data_scope != DATA_SCOPE_ALL:
        if payload.owner_id and payload.owner_id != actor.id:
            raise bad_request("OWNER_FORBIDDEN", "非管理员不能为其他人创建项目")
        if department and department != actor.department:
            raise bad_request("DEPARTMENT_FORBIDDEN", "非管理员只能创建本部门项目")
    if department is None:
        owner = session.get(AppUser, owner_id)
        department = owner.department if owner else actor.department

    project = _solution_project(actor, payload, solution, stage, department, owner_id)
    session.add(project)
    session.flush()
    solution_terminals = solution.get("terminals") or []
    default_terminal = str(solution_terminals[0]) if solution_terminals else None
    created_count = _add_solution_requirements(session, actor, project, solution, default_terminal)

    finalize_new_project(
        session,
        actor,
        project,
        "created_from_solution",
        solution_id=solution["id"],
        solution_code=solution["code"],
        requirement_count=created_count,
    )
    detail = get_project(session, project.id, actor)
    detail["source_solution_id"] = solution["id"]
    detail["source_solution_name"] = solution["name"]
    return detail


def _solution_project(actor, payload, solution, stage, department, owner_id) -> Project:
    return Project(
        tenant_id=actor.tenant_id,
        code=payload.code,
        name=payload.name,
        initial_brief=payload.initial_brief,
        customer_id=payload.customer_id,
        industry=payload.industry or solution["industry_name"],
        endpoints=[
            str(x).strip()
            for x in (
                payload.endpoints
                if payload.endpoints is not None
                else (solution.get("endpoints") or [])
            )
            if str(x).strip()
        ],
        tech_stack=[
            str(x).strip()
            for x in (
                payload.tech_stack
                if payload.tech_stack is not None
                else (solution.get("tech_stack") or [])
            )
            if str(x).strip()
        ],
        region=payload.region,
        stage=stage,
        department=department,
        created_by=actor.id,
        owner_id=owner_id,
    )


def _add_solution_requirements(session, actor, project, solution, default_terminal) -> int:
    seen_atom_ids: set[str] = set()
    used_codes: set[str] = set()
    created_count = 0

    for module in solution.get("modules") or []:
        module_name = str(module.get("name") or module.get("code") or "未分类模块").strip()
        module_id = module.get("module_id")
        for item in module.get("items") or []:
            if item.get("disabled_in_solution"):
                continue
            atom_id = item.get("atom_id")
            if atom_id in seen_atom_ids:
                continue
            seen_atom_ids.add(atom_id)

            atom_version_id = item.get("atom_version_id")
            version = session.get(AtomVersion, atom_version_id) if atom_version_id else None
            scope = (version.scope or {}) if version else {}
            terminals = scope.get("terminals") or []
            roles = scope.get("roles") or []

            base_code = str(item.get("atom_code") or f"SOL-{created_count + 1:03d}").strip().upper()
            req_code = base_code
            suffix = 2
            while req_code in used_codes:
                req_code = f"{base_code}-{suffix}"
                suffix += 1
            used_codes.add(req_code)

            feature_group = str(item.get("feature_group") or "默认分组").strip()
            custom_module_path = f"{module_name} / {feature_group}"
            estimate = normalize_estimate(item.get("effective_estimate") or {})

            session.add(
                ProjectRequirement(
                    tenant_id=actor.tenant_id,
                    project_id=project.id,
                    code=req_code,
                    name=str(item.get("atom_name") or req_code),
                    atom_version_id=atom_version_id,
                    origin="reuse",
                    custom_module_path=custom_module_path,
                    description=item.get("statement") or None,
                    priority="P0" if item.get("requirement_mode") == "required" else "P1",
                    role=str(roles[0]) if roles else None,
                    terminal=str(terminals[0]) if terminals else default_terminal,
                    module_id=module_id,
                    estimate=estimate,
                    source="solution",
                )
            )
            created_count += 1

    return created_count
