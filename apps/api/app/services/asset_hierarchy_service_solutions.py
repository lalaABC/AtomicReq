from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import conflict
from app.models import IndustrySolution, SolutionModuleBinding
from app.schemas.asset_hierarchy import IndustrySolutionCreate, IndustrySolutionUpdate
from app.services import audit_service
from app.services.asset_hierarchy_service_common import _require_solution, normalize_codes
from app.services.asset_hierarchy_service_payload import (
    _build_solution_detail,
    _validate_disableable_codes,
)


def list_industry_solutions(
    session: Session,
    tenant_id: str,
    *,
    industry_name: str | None = None,
    status_filter: str | None = None,
) -> list[dict[str, Any]]:
    stmt = select(IndustrySolution).where(IndustrySolution.tenant_id == tenant_id)
    if industry_name is not None:
        stmt = stmt.where(IndustrySolution.industry_name == industry_name)
    if status_filter is not None:
        stmt = stmt.where(IndustrySolution.status == status_filter)
    solutions = session.exec(
        stmt.order_by(col(IndustrySolution.updated_at).desc(), col(IndustrySolution.code))
    ).all()
    results: list[dict[str, Any]] = []
    for sol in solutions:
        detail = _build_solution_detail(session, sol)
        results.append(
            {
                "id": detail["id"],
                "industry_name": detail["industry_name"],
                "code": detail["code"],
                "name": detail["name"],
                "description": detail["description"],
                "terminals": detail["terminals"],
                "tech_stack": detail["tech_stack"],
                "disabled_atom_codes": detail["disabled_atom_codes"],
                "rule_ids": detail["rule_ids"],
                "flow_ids": detail["flow_ids"],
                "status": detail["status"],
                "module_count": detail["module_count"],
                "active_item_count": detail["active_item_count"],
                "disabled_item_count": detail["disabled_item_count"],
                "role_hours": detail["role_hours"],
                "total_hours": detail["total_hours"],
                "total_days": detail["total_days"],
                "created_at": detail["created_at"],
                "updated_at": detail["updated_at"],
            }
        )
    return results


def create_industry_solution(
    session: Session, actor: Actor, payload: IndustrySolutionCreate
) -> dict[str, Any]:
    code = payload.code.strip().upper()
    if session.exec(
        select(IndustrySolution).where(
            IndustrySolution.tenant_id == actor.tenant_id, IndustrySolution.code == code
        )
    ).first():
        raise conflict("INDUSTRY_SOLUTION_CODE_EXISTS", f"Solution code already exists: {code}")

    solution = IndustrySolution(
        tenant_id=actor.tenant_id,
        industry_name=payload.industry_name.strip(),
        code=code,
        name=payload.name.strip(),
        description=payload.description,
        terminals=payload.terminals,
        tech_stack=payload.tech_stack,
        disabled_atom_codes=normalize_codes(payload.disabled_atom_codes),
        rule_ids=payload.rule_ids,
        flow_ids=payload.flow_ids,
        status=payload.status,
    )
    session.add(solution)
    session.flush()
    audit_service.record(
        session,
        actor,
        object_type="industry_solution",
        object_id=solution.id,
        action="created",
        after={
            "code": solution.code,
            "name": solution.name,
            "industry_name": solution.industry_name,
        },
    )
    session.commit()
    return _build_solution_detail(session, solution)


def get_industry_solution(session: Session, tenant_id: str, solution_id: str) -> dict[str, Any]:
    solution = _require_solution(session, solution_id, tenant_id)
    return _build_solution_detail(session, solution)


def update_industry_solution(
    session: Session, actor: Actor, solution_id: str, payload: IndustrySolutionUpdate
) -> dict[str, Any]:
    solution = _require_solution(session, solution_id, actor.tenant_id)
    if payload.industry_name is not None:
        solution.industry_name = payload.industry_name.strip()
    if payload.name is not None:
        solution.name = payload.name.strip()
    if payload.description is not None:
        solution.description = payload.description
    if payload.terminals is not None:
        solution.terminals = payload.terminals
    if payload.tech_stack is not None:
        solution.tech_stack = payload.tech_stack
    if payload.disabled_atom_codes is not None:
        normalized = normalize_codes(payload.disabled_atom_codes)
        _validate_disableable_codes(session, solution, normalized)
        solution.disabled_atom_codes = normalized
    if payload.rule_ids is not None:
        solution.rule_ids = payload.rule_ids
    if payload.flow_ids is not None:
        solution.flow_ids = payload.flow_ids
    if payload.status is not None:
        solution.status = payload.status

    solution.updated_at = datetime.now(UTC)
    session.add(solution)
    audit_service.record(
        session,
        actor,
        object_type="industry_solution",
        object_id=solution.id,
        action="updated",
        after={"code": solution.code, "status": solution.status},
    )
    session.commit()
    return _build_solution_detail(session, solution)


def delete_industry_solution(session: Session, actor: Actor, solution_id: str) -> dict[str, Any]:
    solution = _require_solution(session, solution_id, actor.tenant_id)
    bindings = list(
        session.exec(
            select(SolutionModuleBinding).where(
                SolutionModuleBinding.tenant_id == actor.tenant_id,
                SolutionModuleBinding.solution_id == solution.id,
            )
        ).all()
    )
    for binding in bindings:
        session.delete(binding)
    session.flush()
    session.delete(solution)
    audit_service.record(
        session,
        actor,
        object_type="industry_solution",
        object_id=solution.id,
        action="deleted",
        before={"code": solution.code, "name": solution.name},
    )
    session.commit()
    return {"id": solution_id, "status": "deleted"}
