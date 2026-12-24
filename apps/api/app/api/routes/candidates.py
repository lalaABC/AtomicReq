from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.api.deps import SessionDep
from app.core.actor import PromotionApproveActorDep, PromotionReviewActorDep
from app.schemas.atom import AtomCode
from app.schemas.candidate import (
    CandidateReviewItem,
    CandidateReviewList,
    CodeConflict,
    CorrectionConflict,
    CorrectionRequest,
    DecisionConflict,
    DecisionDetail,
    Failure,
    ServiceError,
)
from app.services import ai_growth_service, candidate_correction_service, candidate_service

router = APIRouter(
    prefix="/candidates",
    tags=["candidates"],
    responses={
        401: {"model": Failure[ServiceError], "description": "请重新登录"},
        503: {"model": Failure[ServiceError], "description": "开发模式租户尚未就绪"},
    },
)
missing = {"model": Failure[ServiceError], "description": "资源不存在或不可访问"}
restricted = {"model": Failure[ServiceError], "description": "需要资产入库审核权限"}

PromotionType = Literal[
    "solution_package",
    "standard_feature",
    "feature_variant",
    "business_rule",
    "business_process",
    "customer_private",
]


class CandidateAcceptRequest(BaseModel):
    code: AtomCode
    name: str = Field(min_length=1, max_length=200)
    module_path: str = "未分类"
    domain: str | None = None
    statement: str | None = None
    estimate: dict[str, float] = Field(default_factory=dict)
    acceptance: list[dict] = Field(default_factory=list)


class CandidateRejectRequest(BaseModel):
    note: str | None = None


class CandidateAiTweakRequest(BaseModel):
    instruction: str = Field(min_length=1, max_length=2000)


class CandidateDraftRequest(BaseModel):
    raw_text: str = Field(min_length=1, max_length=20000)
    project_id: str | None = None
    model: str | None = None


class CandidateDraftUpdateRequest(BaseModel):
    promotion_type: PromotionType | None = None
    reuse_factor: float | None = Field(default=None, gt=0.0, le=1.0)
    original_hours: float | None = Field(default=None, ge=0.0)
    estimate: dict[str, float] | None = None
    code: str | None = Field(default=None, min_length=2, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    module_path: str | None = None
    domain: str | None = None
    statement: str | None = None
    acceptance: list[dict] | None = None


@router.post(
    "/draft",
    response_model=CandidateReviewItem,
    responses={
        404: missing,
        502: {"model": Failure[ServiceError], "description": "模型暂不可用"},
    },
)
def draft_candidate(
    payload: CandidateDraftRequest, session: SessionDep, actor: PromotionReviewActorDep
):
    return ai_growth_service.draft_candidate(
        session,
        actor,
        raw_text=payload.raw_text,
        project_id=payload.project_id,
        model=payload.model,
    )


@router.get("/decisions", response_model=CandidateReviewList, responses={403: restricted})
def list_decisions(
    session: SessionDep,
    actor: PromotionReviewActorDep,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """读取本租户已裁决的候选记录，供人工更正与审计追溯。"""
    return candidate_correction_service.list_decisions(session, actor, limit, offset)


@router.get("", response_model=CandidateReviewList)
def list_candidates(
    session: SessionDep,
    actor: PromotionReviewActorDep,
    review_status: str | None = "pending",
    project_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    total, rows = candidate_service.list_candidates(
        session,
        actor=actor,
        review_status=review_status,
        project_id=project_id,
        limit=limit,
        offset=offset,
    )
    return {
        "total": total,
        "items": [candidate_service.candidate_dict(row) for row in rows],
    }


@router.get("/{candidate_id}", response_model=CandidateReviewItem, responses={404: missing})
def get_candidate(candidate_id: str, session: SessionDep, actor: PromotionReviewActorDep):
    candidate = candidate_service.get_candidate(session, actor, candidate_id)
    return candidate_service.candidate_dict(candidate)


@router.patch("/{candidate_id}", response_model=CandidateReviewItem, responses={404: missing})
def update_candidate_draft(
    candidate_id: str,
    payload: CandidateDraftUpdateRequest,
    session: SessionDep,
    actor: PromotionReviewActorDep,
):
    candidate = candidate_service.update_candidate_draft(
        session,
        actor,
        candidate_id,
        promotion_type=payload.promotion_type,
        reuse_factor=payload.reuse_factor,
        original_hours=payload.original_hours,
        estimate=payload.estimate,
        code=payload.code,
        name=payload.name,
        module_path=payload.module_path,
        domain=payload.domain,
        statement=payload.statement,
        acceptance=payload.acceptance,
    )
    return candidate_service.candidate_dict(candidate)


@router.post(
    "/{candidate_id}/ai-tweak",
    response_model=CandidateReviewItem,
    responses={404: missing},
)
def ai_tweak_candidate(
    candidate_id: str,
    payload: CandidateAiTweakRequest,
    session: SessionDep,
    actor: PromotionReviewActorDep,
):
    """按自然语言指令就地微调待审草案（复用率 / 工时 / 改名 / 删条）并重算 ROI。"""
    candidate = candidate_service.ai_tweak_candidate(
        session, actor, candidate_id, payload.instruction
    )
    return candidate_service.candidate_dict(candidate)


@router.post(
    "/{candidate_id}/accept",
    response_model=CandidateReviewItem,
    responses={
        404: missing,
        409: {
            "model": Failure[DecisionConflict] | Failure[CodeConflict],
            "description": "终态冲突时重读队列，编码占用时由人改码并确认",
        },
    },
)
def accept_candidate(
    candidate_id: str,
    payload: CandidateAcceptRequest,
    session: SessionDep,
    actor: PromotionApproveActorDep,
):
    candidate = candidate_service.accept_candidate(
        session,
        actor,
        candidate_id,
        code=payload.code,
        name=payload.name,
        module_path=payload.module_path,
        domain=payload.domain,
        statement=payload.statement,
        estimate=payload.estimate,
        acceptance=payload.acceptance,
    )
    return candidate_service.candidate_dict(candidate)


@router.post(
    "/{candidate_id}/reject",
    response_model=CandidateReviewItem,
    responses={
        404: missing,
        409: {"model": Failure[DecisionConflict], "description": "重读候审队列"},
    },
)
def reject_candidate(
    candidate_id: str,
    payload: CandidateRejectRequest,
    session: SessionDep,
    actor: PromotionApproveActorDep,
):
    candidate = candidate_service.reject_candidate(session, actor, candidate_id, payload.note)
    return candidate_service.candidate_dict(candidate)


@router.get(
    "/{candidate_id}/decision",
    response_model=DecisionDetail,
    responses={403: restricted, 404: missing},
)
def get_decision(candidate_id: str, session: SessionDep, actor: PromotionReviewActorDep):
    """读取当前裁决版本、完整审计链、关联资产及本次允许的更正动作。"""
    return candidate_correction_service.get_decision(session, actor, candidate_id)


@router.post(
    "/{candidate_id}/corrections",
    response_model=DecisionDetail,
    responses={
        403: restricted,
        404: missing,
        409: {
            "model": Failure[CorrectionConflict] | Failure[CodeConflict],
            "description": "refresh_decision 时 GET /{candidate_id}/decision；edit_code 时改码",
        },
    },
)
def correct_decision(
    candidate_id: str,
    payload: CorrectionRequest,
    session: SessionDep,
    actor: PromotionApproveActorDep,
):
    """按已核对的版本、结果和资产影响追加人工更正。"""
    return candidate_correction_service.correct_decision(session, actor, candidate_id, payload)
