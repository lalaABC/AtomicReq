from typing import Literal

from pydantic import BaseModel, Field

ModuleKind = Literal["business_module", "legacy_capability_family"]


class ModuleCreate(BaseModel):
    code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    module_path: str = Field(default="未分类", max_length=400)
    description: str | None = None
    parent_id: str | None = None
    kind: ModuleKind = "business_module"
    owner_team: str | None = Field(default=None, max_length=120)
    sort_order: int = 0
    path: str | None = Field(default=None, max_length=400)
    is_navigable: bool = True


class ModuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    module_path: str | None = Field(default=None, max_length=400)
    description: str | None = None
    parent_id: str | None = None
    kind: ModuleKind | None = None
    owner_team: str | None = Field(default=None, max_length=120)
    sort_order: int | None = None
    path: str | None = Field(default=None, max_length=400)
    is_navigable: bool | None = None
    status: Literal["active", "archived"] | None = None
