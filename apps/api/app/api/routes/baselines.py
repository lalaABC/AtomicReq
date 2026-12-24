from fastapi import APIRouter

from app.api.deps import SessionDep
from app.core.actor import ActorDep
from app.models import Baseline
from app.services import baseline_service, project_service

router = APIRouter(prefix="/baselines", tags=["baselines"])


def _baseline(session: SessionDep, actor: ActorDep, baseline_id: str) -> Baseline:
    """Baseline detail/items/verify must follow the parent project data scope."""
    baseline = baseline_service.get_baseline(session, baseline_id, actor.tenant_id)
    project_service.require_project_access(session, baseline.project_id, actor)
    return baseline


@router.get("/{baseline_id}")
def get_baseline(baseline_id: str, session: SessionDep, actor: ActorDep):
    baseline = _baseline(session, actor, baseline_id)
    return {
        "id": baseline.id,
        "project_id": baseline.project_id,
        "kind": baseline.kind,
        "version": baseline.version,
        "content_hash": baseline.content_hash,
        "snapshot": baseline.snapshot,
        "approved_by": baseline.approved_by,
        "approved_at": baseline.approved_at,
    }


@router.get("/{baseline_id}/items")
def list_baseline_items(baseline_id: str, session: SessionDep, actor: ActorDep):
    _baseline(session, actor, baseline_id)
    rows = baseline_service.list_baseline_items(session, baseline_id, actor.tenant_id)
    return [
        {
            "id": row.id,
            "baseline_id": row.baseline_id,
            "project_id": row.project_id,
            "requirement_id": row.requirement_id,
            "atom_id": row.atom_id,
            "atom_version_id": row.atom_version_id,
            "code": row.code,
            "name": row.name,
            "status": row.status,
            "priority": row.priority,
            "role": row.role,
            "terminal": row.terminal,
            "variant_config": row.variant_config,
            "estimate": row.estimate,
            "estimate_total": row.estimate_total,
        }
        for row in rows
    ]


@router.post("/{baseline_id}/verify")
def verify_baseline(baseline_id: str, session: SessionDep, actor: ActorDep):
    _baseline(session, actor, baseline_id)
    return baseline_service.verify_baseline(session, baseline_id, actor.tenant_id)
