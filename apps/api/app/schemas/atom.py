from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field

from app.prototype import paths
from app.schemas.atom_bulk import (  # noqa: F401
    BulkArchiveRequest,
    BulkFamilyRequest,
    BulkPublishRequest,
    BulkTagsRequest,
)


def normalize_atom_code(value: str) -> str:
    cleaned = value.strip().upper()
    if not 2 <= len(cleaned) <= 64:
        raise ValueError("资产编码去除首尾空格并转为大写后须为 2 至 64 个字符")
    if not all(char.isalnum() or char in "-_." for char in cleaned):
        raise ValueError("资产编码只允许字母、数字、连字符、下划线和点")
    return cleaned


AtomCode = Annotated[str, Field(min_length=2, max_length=64), AfterValidator(normalize_atom_code)]


def normalize_source_dir(value: str | None) -> str | None:
    """原始资料目录统一存相对 CORPUS_ROOT 的写法，换机器仍然可读。"""
    return paths.corpus_relative(value) if value else value


SourceDir = Annotated[str | None, AfterValidator(normalize_source_dir)]


class ConfirmationUpdate(BaseModel):
    answer: str | None = Field(default=None, max_length=4000)
    required: bool | None = None


class AtomCreate(BaseModel):
    code: AtomCode
    name: str = Field(min_length=1, max_length=200)
    aliases: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    owner_id: str | None = None
    family_id: str | None = None
    module_id: str | None = None
    domain: str | None = None
    module_path: str = "未分类"
    reuse_scope: Literal["generic", "industry", "customer"] = "generic"
    stability: Literal["stable", "evolving", "experimental"] = "stable"
    complexity: Literal["simple", "medium", "complex"] = "medium"
    semver: str = "0.1.0"
    statement: str = Field(min_length=1)
    scope: dict[str, Any] = Field(default_factory=dict)
    content: dict[str, Any] = Field(default_factory=dict)
    rules: list[Any] = Field(default_factory=list)
    exclusions: list[Any] = Field(default_factory=list)
    estimate: dict[str, float] = Field(default_factory=dict)
    acceptance: list[dict[str, Any]] = Field(default_factory=list)
    # Convenience for seeding / one-shot creation: initial variant options.
    variant: dict[str, Any] | None = None


class AtomVersionCreate(BaseModel):
    semver: str
    statement: str = Field(min_length=1)
    scope: dict[str, Any] = Field(default_factory=dict)
    content: dict[str, Any] = Field(default_factory=dict)
    rules: list[Any] = Field(default_factory=list)
    exclusions: list[Any] = Field(default_factory=list)
    estimate: dict[str, float] = Field(default_factory=dict)
    acceptance: list[dict[str, Any]] = Field(default_factory=list)
    supersedes_id: str | None = None


class AtomUpdate(BaseModel):
    name: str | None = None
    aliases: list[str] | None = None
    tags: list[str] | None = None
    family_id: str | None = None
    module_id: str | None = None
    domain: str | None = None
    module_path: str | None = None
    owner_id: str | None = None
    reuse_scope: Literal["generic", "industry", "customer"] | None = None
    stability: Literal["stable", "evolving", "experimental"] | None = None
    complexity: Literal["simple", "medium", "complex"] | None = None


class AtomVersionUpdate(BaseModel):
    statement: str | None = None
    scope: dict[str, Any] | None = None
    content: dict[str, Any] | None = None
    rules: list[Any] | None = None
    exclusions: list[Any] | None = None
    estimate: dict[str, float] | None = None
    acceptance: list[dict[str, Any]] | None = None


class VariantOptionCreate(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    name: str
    type: Literal["single_select", "multi_select", "boolean", "number", "controlled_text"] = (
        "single_select"
    )
    required: bool = False
    default_value: Any = None
    options: list[Any] = Field(default_factory=list)
    rules: dict[str, Any] = Field(default_factory=dict)
    estimate_delta: dict[str, float] = Field(default_factory=dict)
    acceptance_delta: list[Any] = Field(default_factory=list)


class VariantOptionUpdate(BaseModel):
    name: str | None = None
    type: (
        Literal["single_select", "multi_select", "boolean", "number", "controlled_text"] | None
    ) = None
    required: bool | None = None
    default_value: Any = None
    options: list[Any] | None = None
    rules: dict[str, Any] | None = None
    estimate_delta: dict[str, float] | None = None
    acceptance_delta: list[Any] | None = None


class DerivedVariantCreate(BaseModel):
    code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    base_atom_version_id: str
    project_id: str | None = None
    variant_kind: Literal["customer", "industry", "phase", "simplified", "enhancement"] = "customer"
    delta: dict[str, Any] = Field(default_factory=dict)
    rationale: str | None = None


class PromoteVariantRequest(BaseModel):
    semver: str | None = None
    level: Literal["major", "minor", "patch"] = "minor"


class DependencyCreate(BaseModel):
    source_version_id: str
    target_atom_id: str
    target_version_id: str | None = None
    type: Literal["required", "conditional", "exclusive", "alternative", "shared", "composite"] = (
        "required"
    )
    condition: str | None = None
    strength: float = Field(default=0.8, ge=0, le=1)
    auto_include: bool = False
    rationale: str | None = None


class ProjectCreate(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    initial_brief: str | None = Field(default=None, max_length=12000)
    name: str = Field(min_length=1, max_length=200)
    customer_id: str | None = None
    industry: str | None = None
    endpoints: list[str] = Field(default_factory=list)
    tech_stack: list[str] = Field(default_factory=list)
    region: str | None = None
    stage: str = "lead"
    department: str | None = Field(default=None, max_length=128)
    owner_id: str | None = None
    business_date: datetime | None = None
    source_dir: SourceDir = None


class ProjectCreateFromSolution(BaseModel):
    solution_id: str = Field(min_length=1)
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    customer_id: str | None = None
    industry: str | None = None
    endpoints: list[str] | None = None
    tech_stack: list[str] | None = None
    region: str | None = None
    initial_brief: str | None = Field(default=None, max_length=12000)
    stage: str = "scoping"
    department: str | None = Field(default=None, max_length=128)
    owner_id: str | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    customer_id: str | None = None
    industry: str | None = None
    endpoints: list[str] | None = None
    tech_stack: list[str] | None = None
    initial_brief: str | None = Field(default=None, max_length=12000)
    sync_requirement_terminals: bool = False
    region: str | None = None
    stage: str | None = None
    department: str | None = Field(default=None, max_length=128)
    owner_id: str | None = None
    business_date: datetime | None = None
    source_dir: SourceDir = None
    status: str | None = None


class ProjectRequirementCreate(BaseModel):
    code: str | None = Field(default=None, min_length=2, max_length=64)
    name: str | None = None
    atom_version_id: str | None = None
    origin: Literal["reuse", "variant", "greenfield"] = "reuse"
    custom_module_path: str | None = None
    description: str | None = None
    estimate: dict[str, float] | None = None
    derived_variant_id: str | None = None
    variant_config: dict[str, Any] = Field(default_factory=dict)
    priority: str = "P1"
    role: str | None = None
    terminal: str | None = None
    layer: Literal["frontend", "backend", "both"] | None = None
    page_name: str | None = None
    backend_dependencies: list[str] = Field(default_factory=list)
    project_rules: list[Any] = Field(default_factory=list)
    exclusions: list[Any] = Field(default_factory=list)
    acceptance_overrides: list[Any] = Field(default_factory=list)
    include_dependency_atom_ids: list[str] = Field(default_factory=list)
    capability_template_id: str | None = None
    capability_template_version_id: str | None = None
    module_id: str | None = None
    assembly_run_id: str | None = None
    assembly_candidate_id: str | None = None
    process_refs: list[Any] = Field(default_factory=list)
    source: str = "manual"


class ProjectRequirementUpdate(BaseModel):
    name: str | None = None
    priority: str | None = None
    role: str | None = None
    terminal: str | None = None
    layer: Literal["frontend", "backend", "both"] | None = None
    page_name: str | None = None
    backend_dependencies: list[str] | None = None
    status: str | None = None
    custom_module_path: str | None = None
    description: str | None = None
    estimate: dict[str, float] | None = None
    variant_config: dict[str, Any] | None = None
    project_rules: list[Any] | None = None
    exclusions: list[Any] | None = None
    acceptance_overrides: list[Any] | None = None


class ReviewAdjustmentInput(BaseModel):
    requirement_id: str = Field(min_length=1)
    estimate: dict[str, float] = Field(default_factory=dict)
    reason: str = Field(min_length=1, max_length=2000)


class ProjectReviewSubmit(BaseModel):
    comment: str | None = Field(default=None, max_length=4000)


class ProjectReviewApprove(BaseModel):
    comment: str | None = Field(default=None, max_length=4000)
    adjustments: list[ReviewAdjustmentInput] = Field(default_factory=list)


class ProjectReviewReject(BaseModel):
    comment: str = Field(min_length=1, max_length=4000)


class BaselineCreate(BaseModel):
    kind: Literal["Q", "S", "D"]
    version: str = Field(min_length=1, max_length=40)
    snapshot: dict[str, Any] | None = None


class CriterionCreate(BaseModel):
    seq: int | None = None
    scenario: str = Field(min_length=1)
    given: str | None = None
    when: str | None = None
    then: str | None = None
    variant_condition: str | None = None
    category: Literal["main", "exception", "boundary", "permission", "nfr"] = "main"


class TestCaseReviewRequest(BaseModel):
    review_status: Literal["approved", "rejected", "generated_draft"]
    note: str | None = None


class DocumentGenerateRequest(BaseModel):
    phase: Literal["draft", "final"] = "draft"
    confirmed: bool = Field(default=False, strict=True)
    source_hash: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    extra_instruction: str | None = Field(default=None, max_length=2000)


class DocumentAssembleRequest(BaseModel):
    template_key: str = "requirement_spec"
    baseline_id: str | None = None
    content_version: str = "1.0.0"


class ExportRequest(BaseModel):
    format: Literal["md", "docx", "xlsx", "json"] = "docx"
    purpose: Literal["quotation", "delivery", "internal", "review"] = "delivery"


class AtomVersionSummary(BaseModel):
    id: str
    semver: str
    status: str
    statement: str
    content_hash: str
    estimate: dict[str, Any] = Field(default_factory=dict)
    published_at: datetime | None = None


class AtomSummary(BaseModel):
    id: str
    code: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    module_path: str
    family_id: str | None = None
    family_name: str | None = None
    module_id: str | None = None
    domain: str | None = None
    reuse_scope: str = "generic"
    stability: str = "stable"
    complexity: str = "medium"
    quality_score: float = 0.0
    usage_count: int = 0
    status: str
    current_version: AtomVersionSummary | None = None


class AtomDetail(AtomSummary):
    versions: list[AtomVersionSummary] = Field(default_factory=list)
    variant_options: list[dict[str, Any]] = Field(default_factory=list)
    acceptance_criteria: list[dict[str, Any]] = Field(default_factory=list)
    quality_checks: list[dict[str, Any]] = Field(default_factory=list)
    dependencies: list[dict[str, Any]] = Field(default_factory=list)
    scope: dict[str, Any] = Field(default_factory=dict)
    content: dict[str, Any] = Field(default_factory=dict)
    rules: list[Any] = Field(default_factory=list)
    exclusions: list[Any] = Field(default_factory=list)


class SearchHit(BaseModel):
    atom_id: str
    version_id: str
    code: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    statement: str
    module_path: str
    family_id: str | None = None
    family_name: str | None = None
    module_id: str | None = None
    capability_template_ids: list[str] = Field(default_factory=list)
    object_type: str | None = None
    capability: str | None = None
    subcapability: str | None = None
    industry: str | None = None
    requirement_type: str | None = None
    quality_score: float = 0.0
    usage_count: int = 0
    tags: list[str] = Field(default_factory=list)
    terminals: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)
    status: str
    semver: str | None = None
    version_count: int = 0
    estimate_total: float = 0.0
    variant_count: int = 0
    acceptance_count: int = 0
    updated_at: datetime | None = None
    score: float
    matched_terms: list[str] = Field(default_factory=list)


class SearchResponse(BaseModel):
    total: int
    items: list[SearchHit]
    query: str
    mode: str = "keyword"
