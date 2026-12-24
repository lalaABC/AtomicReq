from fastapi import APIRouter, Depends

from app.api.deps import SessionDep
from app.api.routes.projects_access import project_access
from app.core.actor import ActorDep
from app.schemas.atom import ProjectReviewApprove, ProjectReviewReject, ProjectReviewSubmit
from app.services import project_review_lifecycle
from app.services.project_review_decision_flow import decide_review

router = APIRouter()


@router.get("/{project_id}/confirmation-questions", dependencies=[Depends(project_access)])
def confirmation_questions(project_id: str, session: SessionDep, actor: ActorDep):
    return project_review_lifecycle.confirmation_questions(session, actor, project_id)


@router.get("/{project_id}/confirmation-questions/state", dependencies=[Depends(project_access)])
def confirmation_state(project_id: str, session: SessionDep, actor: ActorDep):
    return project_review_lifecycle.confirmation_state(session, actor, project_id)


@router.post("/{project_id}/reviews/{review_id}/revision", dependencies=[Depends(project_access)])
def open_revision(project_id: str, review_id: str, session: SessionDep, actor: ActorDep):
    return project_review_lifecycle.open_revision(session, actor, project_id, review_id)


@router.post("/{project_id}/reviews", dependencies=[Depends(project_access)])
def submit_project_review(
    project_id: str, payload: ProjectReviewSubmit, session: SessionDep, actor: ActorDep
):
    return project_review_lifecycle.submit_review(session, actor, project_id, payload.comment)


@router.get("/{project_id}/reviews", dependencies=[Depends(project_access)])
def list_project_reviews(project_id: str, session: SessionDep, actor: ActorDep):
    return project_review_lifecycle.list_reviews(session, actor, project_id)


@router.get("/{project_id}/reviews/{review_id}", dependencies=[Depends(project_access)])
def get_project_review(project_id: str, review_id: str, session: SessionDep, actor: ActorDep):
    return project_review_lifecycle.get_review(session, actor, project_id, review_id)


@router.post("/{project_id}/reviews/{review_id}/approve", dependencies=[Depends(project_access)])
def approve_project_review(
    project_id: str,
    review_id: str,
    payload: ProjectReviewApprove,
    session: SessionDep,
    actor: ActorDep,
):
    return decide_review(
        session,
        actor,
        project_id,
        review_id,
        approve=True,
        comment=payload.comment,
        adjustments=[item.model_dump() for item in payload.adjustments],
    )


@router.post("/{project_id}/reviews/{review_id}/reject", dependencies=[Depends(project_access)])
def reject_project_review(
    project_id: str,
    review_id: str,
    payload: ProjectReviewReject,
    session: SessionDep,
    actor: ActorDep,
):
    return decide_review(
        session,
        actor,
        project_id,
        review_id,
        approve=False,
        comment=payload.comment,
    )
