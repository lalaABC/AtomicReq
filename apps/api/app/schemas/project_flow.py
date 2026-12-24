from typing import Any

from pydantic import BaseModel, Field


class ProjectFlowCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    steps: list[dict[str, Any]] = Field(default_factory=list)
    related_requirement_codes: list[str] = Field(default_factory=list)
    note: str | None = None


class ProjectFlowUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    steps: list[dict[str, Any]] | None = None
    related_requirement_codes: list[str] | None = None
    note: str | None = None
