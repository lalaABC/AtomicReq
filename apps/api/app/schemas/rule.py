from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

RuleTargetType = Literal[
    "capability_template",
    "atom",
    "module",
    "process",
    "project",
    "industry_solution",
]
RuleSeverity = Literal["blocking", "warning", "info"]


class RuleCreate(BaseModel):
    code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    rule_type: str = Field(min_length=2, max_length=60)
    scope: Literal["universal", "industry", "customer"] = "universal"
    description: str | None = None
    owner_team: str | None = Field(default=None, max_length=120)
    status: Literal["draft", "active", "archived"] = "active"
    version: str = "1.0.0"
    statement: str = Field(min_length=1)
    parameter_schema: dict[str, Any] = Field(default_factory=dict)
    default_params: dict[str, Any] = Field(default_factory=dict)
    applies_to_type: RuleTargetType | None = None
    applies_to_id: str | None = None
    severity: RuleSeverity = "warning"
    examples: list[Any] = Field(default_factory=list)

    @field_validator("code")
    @classmethod
    def code_is_slug(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not all(ch.isalnum() or ch in "-_." for ch in cleaned):
            raise ValueError("code may only contain letters, digits, '-', '_' and '.'")
        return cleaned

    @field_validator("version")
    @classmethod
    def version_is_semver(cls, value: str) -> str:
        parts = value.split(".")
        if len(parts) != 3 or any(not part.isdigit() for part in parts):
            raise ValueError("version must be semver like 1.0.0")
        return value


class RuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    rule_type: str | None = Field(default=None, min_length=2, max_length=60)
    scope: Literal["universal", "industry", "customer"] | None = None
    description: str | None = None
    owner_team: str | None = Field(default=None, max_length=120)
    status: Literal["draft", "active", "archived"] | None = None
    version: str | None = Field(default=None, max_length=40)
    statement: str | None = Field(default=None, min_length=1)
    parameter_schema: dict[str, Any] | None = None
    default_params: dict[str, Any] | None = None
    applies_to_type: RuleTargetType | None = None
    applies_to_id: str | None = None
    severity: RuleSeverity | None = None
    examples: list[Any] | None = None

    @field_validator("version")
    @classmethod
    def version_is_semver(cls, value: str | None) -> str | None:
        if value is None:
            return value
        parts = value.split(".")
        if len(parts) != 3 or any(not part.isdigit() for part in parts):
            raise ValueError("version must be semver like 1.0.0")
        return value


class RuleBindingCreate(BaseModel):
    rule_version_id: str | None = None
    target_type: RuleTargetType
    target_id: str = Field(min_length=1)
    condition: str | None = None
    priority: int = 0
    required: bool = True


class RuleConfigUpsert(BaseModel):
    rule_id: str
    rule_version_id: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    note: str | None = None
