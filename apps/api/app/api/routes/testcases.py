from fastapi import APIRouter

from app.api.deps import SessionDep
from app.core.actor import AssetEditActorDep, AssetViewActorDep
from app.schemas.atom import CriterionCreate, TestCaseReviewRequest
from app.services import testcase_service

router = APIRouter(tags=["testcases"])


@router.post("/atom-versions/{version_id}/acceptance")
def add_acceptance(
    version_id: str, payload: CriterionCreate, session: SessionDep, actor: AssetEditActorDep
):
    criterion = testcase_service.add_criterion(session, actor, "atom_version", version_id, payload)
    return {
        "id": criterion.id,
        "seq": criterion.seq,
        "scenario": criterion.scenario,
        "category": criterion.category,
    }


@router.get("/atom-versions/{version_id}/acceptance")
def list_acceptance(version_id: str, session: SessionDep, actor: AssetViewActorDep):
    rows = testcase_service.list_version_criteria(session, version_id, actor.tenant_id)
    return [
        {
            "id": row.id,
            "seq": row.seq,
            "scenario": row.scenario,
            "given": row.given,
            "when": row.when,
            "then": row.then,
            "variant_condition": row.variant_condition,
            "category": row.category,
        }
        for row in rows
    ]


@router.post("/atom-versions/{version_id}/testcases/generate")
def generate_testcases(version_id: str, session: SessionDep, actor: AssetEditActorDep):
    cases = testcase_service.generate_for_version(session, actor, version_id)
    return {"created": len(cases), "codes": [case.code for case in cases]}


@router.patch("/testcases/{case_id}/review")
def review_testcase(
    case_id: str, payload: TestCaseReviewRequest, session: SessionDep, actor: AssetEditActorDep
):
    case = testcase_service.review_case(session, actor, case_id, payload.review_status)
    return {
        "id": case.id,
        "code": case.code,
        "review_status": case.review_status,
    }
