from fastapi import APIRouter, Depends

from app.api.deps import SessionDep
from app.api.routes.projects_access import project_access
from app.core.actor import ActorDep
from app.schemas.atom import BaselineCreate
from app.services import baseline_service, testcase_service

router = APIRouter()


@router.post("/{project_id}/baselines", dependencies=[Depends(project_access)])
def create_baseline(project_id: str, payload: BaselineCreate, session: SessionDep, actor: ActorDep):
    baseline = baseline_service.create_baseline(
        session, actor, project_id, payload.kind, payload.version, payload.snapshot
    )
    return {
        "id": baseline.id,
        "project_id": baseline.project_id,
        "kind": baseline.kind,
        "version": baseline.version,
        "content_hash": baseline.content_hash,
        "approved_at": baseline.approved_at,
    }


@router.get("/{project_id}/baselines", dependencies=[Depends(project_access)])
def list_baselines(project_id: str, session: SessionDep, actor: ActorDep):
    rows = baseline_service.list_baselines(session, project_id, actor.tenant_id)
    return [
        {
            "id": row.id,
            "kind": row.kind,
            "version": row.version,
            "content_hash": row.content_hash,
            "approved_at": row.approved_at,
        }
        for row in rows
    ]


@router.get("/{project_id}/coverage", dependencies=[Depends(project_access)])
def coverage(project_id: str, session: SessionDep, actor: ActorDep):
    return testcase_service.coverage(session, project_id, actor.tenant_id)


@router.post("/{project_id}/testcases/generate", dependencies=[Depends(project_access)])
def generate_project_testcases(project_id: str, session: SessionDep, actor: ActorDep):
    cases = testcase_service.generate_for_project(session, actor, project_id)
    return {"created": len(cases), "codes": [case.code for case in cases]}


@router.get("/{project_id}/testcases", dependencies=[Depends(project_access)])
def list_project_testcases(project_id: str, session: SessionDep, actor: ActorDep):
    rows = testcase_service.list_cases(session, actor.tenant_id, project_id)
    return [
        {
            "id": row.id,
            "code": row.code,
            "title": row.title,
            "category": row.category,
            "priority": row.priority,
            "review_status": row.review_status,
        }
        for row in rows
    ]
