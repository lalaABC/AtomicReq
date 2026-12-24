"""项目记忆账本的请求体契约。"""

from typing import Any, Literal

from pydantic import BaseModel, Field


class ProjectMemoryCreate(BaseModel):
    category: Literal["fact", "decision", "exclusion", "waiver", "preference"]
    title: str | None = Field(default=None, max_length=120)
    content: str = Field(min_length=1)
    scope_key: str | None = Field(default=None, max_length=160)
    # 人工直写只允许人工或闭环质检豁免两个来源。
    source: Literal["human", "closure_review"] = "human"
    source_ref: dict[str, Any] = Field(default_factory=dict)


class ProjectMemoryUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    content: str | None = Field(default=None, min_length=1)
    category: Literal["fact", "decision", "exclusion", "waiver", "preference"] | None = None
    scope_key: str | None = Field(default=None, max_length=160)


class ProjectMemoryConfirm(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    content: str | None = Field(default=None, min_length=1)
    category: Literal["fact", "decision", "exclusion", "waiver", "preference"] | None = None
