from typing import Any, Literal

from pydantic import BaseModel, Field


class FamilyCreate(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    module_path: str = "未分类"
    description: str | None = None


class FamilyUpdate(BaseModel):
    name: str | None = None
    module_path: str | None = None
    description: str | None = None
    status: str | None = None


class CompositionItemCreate(BaseModel):
    atom_version_id: str
    group_key: str = "default"
    group_type: Literal["required", "optional", "alternative"] = "required"
    is_default: bool = False
    variant_config: dict[str, Any] = Field(default_factory=dict)
    quantity: float = Field(default=1.0, gt=0)
    sort_order: int = 0
    notes: str | None = None


class CompositionTemplateCreate(BaseModel):
    code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    version: str = "1.0.0"
    status: str = "active"
    items: list[CompositionItemCreate] = Field(default_factory=list)


class CompositionTemplateUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    version: str | None = None
    status: str | None = None


class InstantiateTemplateRequest(BaseModel):
    project_id: str
    include_optional: bool = False
    include_item_ids: list[str] = Field(default_factory=list)
    code_prefix: str | None = None
