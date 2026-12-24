from typing import Any, Literal

from pydantic import BaseModel, Field

AssetStatus = Literal["draft", "active", "archived"]
RequirementMode = Literal["required", "optional"]
CowStrategy = Literal["fork_variant", "update_master", "local_override"]


class IndustrySolutionCreate(BaseModel):
    industry_name: str = Field(min_length=1, max_length=120)
    code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    terminals: list[str] = Field(default_factory=list)
    tech_stack: dict[str, Any] | list[Any] = Field(default_factory=dict)
    disabled_atom_codes: list[str] = Field(default_factory=list)
    rule_ids: list[str] = Field(default_factory=list)
    flow_ids: list[str] = Field(default_factory=list)
    status: AssetStatus = "draft"


class IndustrySolutionUpdate(BaseModel):
    industry_name: str | None = Field(default=None, min_length=1, max_length=120)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    terminals: list[str] | None = None
    tech_stack: dict[str, Any] | list[Any] | None = None
    disabled_atom_codes: list[str] | None = None
    rule_ids: list[str] | None = None
    flow_ids: list[str] | None = None
    status: AssetStatus | None = None


class SolutionModuleBindRequest(BaseModel):
    module_variant_id: str
    sort_order: int = 0


class SolutionDisabledAtomsRequest(BaseModel):
    atom_code: str | None = None
    disabled: bool | None = None
    disabled_atom_codes: list[str] | None = None


class ModuleVariantCreate(BaseModel):
    module_id: str | None = None
    code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    diff_note: str | None = None
    tech_stack: list[Any] | dict[str, Any] = Field(default_factory=list)
    status: AssetStatus = "draft"


class ModuleVariantUpdate(BaseModel):
    module_id: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    diff_note: str | None = None
    tech_stack: list[Any] | dict[str, Any] | None = None
    status: AssetStatus | None = None


class ModuleVariantItemCreate(BaseModel):
    atom_id: str
    atom_version_id: str | None = None
    feature_group: str = Field(default="默认分组", min_length=1, max_length=120)
    requirement_mode: RequirementMode = "required"
    sort_order: int = 0
    local_estimate_override: dict[str, float | int] | None = None


class EditFeatureCowRequest(BaseModel):
    strategy: CowStrategy = "fork_variant"
    # Fork / master fields
    new_code: str | None = Field(default=None, min_length=2, max_length=80)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    statement: str | None = None
    scope: dict[str, Any] | None = None
    content: dict[str, Any] | None = None
    rules: list[Any] | None = None
    exclusions: list[Any] | None = None
    estimate: dict[str, float | int] | None = None
    acceptance: list[dict[str, Any]] | None = None
    # Module item local fields
    feature_group: str | None = Field(default=None, min_length=1, max_length=120)
    requirement_mode: RequirementMode | None = None
    local_estimate_override: dict[str, float | int] | None = None
    clear_local_estimate_override: bool = False
