from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import SessionDep
from app.core.actor import ActorDep
from app.services import (
    acceptance_draft_service,
    closure_review_service,
    project_service,
    scope_batch_estimate,
    scope_readiness,
)

router = APIRouter(
    prefix="/projects/{project_id}/closure-review",
    tags=["closure-review"],
)


def project_access(project_id: str, session: SessionDep, actor: ActorDep) -> None:
    """沿用项目数据范围校验；不可见项目返回 404，避免泄露存在性。"""
    project_service.require_project_access(session, project_id, actor)


class ClosureReviewRequest(BaseModel):
    """只接受模型覆盖与本次附加审核指引；业务快照只能由服务端构建。"""

    model: str | None = Field(default=None, max_length=200)
    extra_instruction: str | None = Field(default=None, max_length=2000)


class DraftAcceptanceRequest(BaseModel):
    """按条为项目需求生成专属验收草稿的请求体。"""

    requirement_ids: list[str] = Field(default_factory=list, max_length=50)


@router.get("", dependencies=[Depends(project_access)])
def get_project_closure_review(project_id: str, session: SessionDep, actor: ActorDep):
    return closure_review_service.get_closure_review(session, actor, project_id)


@router.post("/draft-acceptance", dependencies=[Depends(project_access)])
def post_draft_acceptance(
    project_id: str,
    session: SessionDep,
    actor: ActorDep,
    payload: DraftAcceptanceRequest | None = None,
):
    return acceptance_draft_service.draft_acceptance_for_requirements(
        session,
        actor,
        project_id,
        requirement_ids=payload.requirement_ids if payload is not None else None,
    )


@router.get("/readiness", dependencies=[Depends(project_access)])
def get_project_scope_readiness(project_id: str, session: SessionDep, actor: ActorDep):
    return scope_readiness.evaluate_scope_readiness(session, actor, project_id)


@router.post("/review-and-estimate", dependencies=[Depends(project_access)])
def post_review_and_estimate(
    project_id: str,
    session: SessionDep,
    actor: ActorDep,
    payload: ClosureReviewRequest | None = None,
):
    return scope_batch_estimate.review_and_estimate(
        session,
        actor,
        project_id,
        model=payload.model if payload is not None else None,
        extra_instruction=payload.extra_instruction if payload is not None else None,
    )


@router.post("/estimate-pending", dependencies=[Depends(project_access)])
def post_estimate_pending(
    project_id: str,
    session: SessionDep,
    actor: ActorDep,
    payload: ClosureReviewRequest | None = None,
):
    return scope_batch_estimate.estimate_pending_greenfield(
        session,
        actor,
        project_id,
        model=payload.model if payload is not None else None,
    )


@router.post("", dependencies=[Depends(project_access)])
def post_project_closure_review(
    project_id: str,
    session: SessionDep,
    actor: ActorDep,
    payload: ClosureReviewRequest | None = None,
):
    return closure_review_service.run_closure_review(
        session,
        actor,
        project_id,
        model=payload.model if payload is not None else None,
        extra_instruction=payload.extra_instruction if payload is not None else None,
    )
