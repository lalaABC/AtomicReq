from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import SolutionModuleBinding
from app.schemas.asset_hierarchy import SolutionDisabledAtomsRequest, SolutionModuleBindRequest
from app.services import audit_service
from app.services.asset_hierarchy_service_common import (
    _require_module_variant,
    _require_solution,
    normalize_codes,
)
from app.services.asset_hierarchy_service_payload import (
    _build_solution_detail,
    _validate_disableable_codes,
)


def bind_solution_module(
    session: Session, actor: Actor, solution_id: str, payload: SolutionModuleBindRequest
) -> dict[str, Any]:
    solution = _require_solution(session, solution_id, actor.tenant_id)
    variant = _require_module_variant(session, payload.module_variant_id, actor.tenant_id)

    existing = session.exec(
        select(SolutionModuleBinding).where(
            SolutionModuleBinding.solution_id == solution.id,
            SolutionModuleBinding.module_variant_id == variant.id,
        )
    ).first()
    if existing is not None:
        raise conflict(
            "SOLUTION_MODULE_ALREADY_BOUND",
            f"Module variant {variant.code} is already bound to solution {solution.code}",
        )

    binding = SolutionModuleBinding(
        tenant_id=actor.tenant_id,
        solution_id=solution.id,
        module_variant_id=variant.id,
        sort_order=payload.sort_order,
    )
    session.add(binding)
    solution.updated_at = datetime.now(UTC)
    session.add(solution)
    audit_service.record(
        session,
        actor,
        object_type="industry_solution",
        object_id=solution.id,
        action="module_bound",
        after={"module_variant_id": variant.id, "module_variant_code": variant.code},
    )
    session.commit()
    return _build_solution_detail(session, solution)


def unbind_solution_module(
    session: Session, actor: Actor, solution_id: str, module_variant_id: str
) -> dict[str, Any]:
    solution = _require_solution(session, solution_id, actor.tenant_id)
    binding = session.exec(
        select(SolutionModuleBinding).where(
            SolutionModuleBinding.tenant_id == actor.tenant_id,
            SolutionModuleBinding.solution_id == solution.id,
            SolutionModuleBinding.module_variant_id == module_variant_id,
        )
    ).first()
    if binding is None:
        raise not_found("solution_module_binding", module_variant_id)

    session.delete(binding)
    solution.updated_at = datetime.now(UTC)
    session.add(solution)
    audit_service.record(
        session,
        actor,
        object_type="industry_solution",
        object_id=solution.id,
        action="module_unbound",
        before={"module_variant_id": module_variant_id},
    )
    session.commit()
    return _build_solution_detail(session, solution)


def update_solution_disabled_atoms(
    session: Session, actor: Actor, solution_id: str, payload: SolutionDisabledAtomsRequest
) -> dict[str, Any]:
    solution = _require_solution(session, solution_id, actor.tenant_id)
    current = normalize_codes(solution.disabled_atom_codes)

    if payload.disabled_atom_codes is not None:
        next_codes = normalize_codes(payload.disabled_atom_codes)
        _validate_disableable_codes(session, solution, next_codes)
    elif payload.atom_code is not None:
        code = payload.atom_code.strip().upper()
        should_disable = payload.disabled if payload.disabled is not None else (code not in current)
        if should_disable:
            _validate_disableable_codes(session, solution, [code])
            next_codes = normalize_codes([*current, code])
        else:
            next_codes = [c for c in current if c != code]
    else:
        raise bad_request(
            "DISABLED_ATOMS_PAYLOAD_REQUIRED",
            "Provide either atom_code or disabled_atom_codes",
        )

    solution.disabled_atom_codes = next_codes
    solution.updated_at = datetime.now(UTC)
    session.add(solution)
    audit_service.record(
        session,
        actor,
        object_type="industry_solution",
        object_id=solution.id,
        action="disabled_atoms_updated",
        before={"disabled_atom_codes": current},
        after={"disabled_atom_codes": next_codes},
    )
    session.commit()
    return _build_solution_detail(session, solution)
