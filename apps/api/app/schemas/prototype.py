from typing import Literal

from pydantic import AliasChoices, BaseModel, Field


class PrototypeCreate(BaseModel):
    project_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)


class PrototypeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)


class LockedPagesUpdate(BaseModel):
    locked_pages: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("locked_pages", "lockedPages"),
    )


class AnnotationCreate(BaseModel):
    page_id: str = Field(min_length=1, max_length=40)
    selector: str = Field(min_length=1, max_length=2000)
    rect: dict = Field(default_factory=dict)
    note: str = ""


class AnnotationUpdate(BaseModel):
    note: str | None = None
    status: Literal["open", "resolved"] | None = None


class ReviseRequest(BaseModel):
    pageId: str = Field(min_length=1, max_length=40)
    scope: Literal["page", "region"] = "page"
    selector: str | None = Field(default=None, max_length=2000)
    instruction: str = Field(min_length=1, max_length=4000)
    annotationIds: list[str] | None = None


class FormFieldChange(BaseModel):
    requirement_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")
    description: str = Field(default="", max_length=500)
    required: bool = True


class RunCreate(BaseModel):
    mode: Literal["plan", "generate", "spec"] = "plan"
    prompt: str | None = Field(default=None, max_length=20000)
    spec: str | None = Field(default=None, max_length=2000)


class RunApprove(BaseModel):
    pages: list[str] | None = None
    endpoints: list[str] | None = None
    comment: str | None = Field(default=None, max_length=2000)
