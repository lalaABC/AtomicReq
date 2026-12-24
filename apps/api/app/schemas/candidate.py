from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.atom import AtomCode

type ReviewAction = Literal["accept", "reject"]
type DecisionStatus = Literal["accepted", "rejected"]
type AssetEffect = Literal["archive_draft", "restore_draft", "create_draft"]


class CandidateAcceptRequest(BaseModel):
    code: AtomCode
    name: str = Field(min_length=1, max_length=200)
    module_path: str = "未分类"
    domain: str | None = None
    statement: str | None = None
    estimate: dict[str, float] = Field(default_factory=dict)
    acceptance: list[dict] = Field(default_factory=list)


class CandidateReviewItem(BaseModel):
    id: str
    project_id: str | None
    raw_text: str
    statement: str | None
    module_path: str | None
    review_status: str = Field(description="包含历史状态，当前可发起的裁决见 available_actions")
    available_actions: list[ReviewAction]
    confidence: float
    draft: dict[str, Any] = Field(description="候审草案原文，历史草案可为空或包含扩展字段")
    matched_atom_id: str | None
    created_at: Annotated[str, Field(json_schema_extra={"format": "date-time"})] | None
    promotion_type: str = Field(description="入库类型：solution_package / standard_feature 等")
    roi: dict[str, float] | None = Field(description="推广 ROI 测算，草案缺失时为 null")


class CandidateReviewList(BaseModel):
    total: int
    items: list[CandidateReviewItem]


class ServiceError[CodeT: str](BaseModel):
    code: CodeT
    message: str


class RefreshQueue(BaseModel):
    review_status: str
    available_actions: list[ReviewAction]
    next_action: Literal["refresh_candidates"]


class DecisionConflict(ServiceError):
    code: Literal[
        "CANDIDATE_ALREADY_ACCEPTED", "CANDIDATE_ALREADY_REJECTED", "CANDIDATE_REVIEW_UNAVAILABLE"
    ]
    details: RefreshQueue


class EditCode(BaseModel):
    field: Literal["code"]
    next_action: Literal["edit_code"]


class CodeConflict(ServiceError):
    code: Literal["ATOM_CODE_EXISTS"]
    details: EditCode


class Failure[Error: ServiceError](BaseModel):
    success: Literal[False]
    error: Error


class CorrectionBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: str = Field(min_length=1, description="详情中亲自核对过的裁决版本")
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class ArchiveDraft(CorrectionBase):
    target_status: Literal["rejected"]
    asset_effect: Literal["archive_draft"]


class RestoreDraft(CorrectionBase):
    target_status: Literal["accepted"]
    asset_effect: Literal["restore_draft"]


class CreateDraft(CorrectionBase):
    target_status: Literal["accepted"]
    asset_effect: Literal["create_draft"]
    draft: CandidateAcceptRequest


CorrectionRequest = Annotated[
    ArchiveDraft | RestoreDraft | CreateDraft, Field(discriminator="asset_effect")
]


class CorrectionAction(BaseModel):
    target_status: DecisionStatus
    asset_effect: AssetEffect
    reason_required: Literal[True] = True


class DecisionRecord(BaseModel):
    id: str
    action: Literal["accepted", "rejected", "corrected"]
    from_status: str | None
    to_status: str | None
    original_decision_id: str | None
    previous_decision_id: str | None
    actor_id: str
    actor_name: str | None
    role: str
    at: datetime
    reason: str | None
    atom_id: str | None
    asset_effect: AssetEffect | None
    asset_version_id: str | None


class DecisionAsset(BaseModel):
    id: str
    code: str
    name: str
    status: str
    version_id: str | None


class DecisionDetail(BaseModel):
    candidate: CandidateReviewItem
    recorded_note: str | None
    version: str | None
    history: list[DecisionRecord]
    asset: DecisionAsset | None
    available_actions: list[CorrectionAction]
    blockers: list[str]


class ReadDecision(BaseModel):
    next_action: Literal["refresh_decision"]
    candidate_id: str


class CorrectionConflict(ServiceError):
    code: Literal["CANDIDATE_DECISION_STALE", "CANDIDATE_CORRECTION_BLOCKED"]
    details: ReadDecision
