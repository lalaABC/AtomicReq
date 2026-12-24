from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

StepType = Literal["requirement", "approval", "notification", "decision", "handoff"]


class ProcessStepCreate(BaseModel):
    seq: int = Field(ge=1)
    step_key: str = Field(min_length=1, max_length=80)
    step_type: StepType = "requirement"
    atom_version_id: str | None = None
    capability_template_id: str | None = None
    role: str | None = None
    terminal: str | None = None
    condition: str | None = None
    rule_refs: list[Any] = Field(default_factory=list)
    inputs: dict[str, Any] = Field(default_factory=dict)
    outputs: dict[str, Any] = Field(default_factory=dict)
    optional: bool = False
    next_step_key: str | None = None
    reject_branch: str | None = None


class ProcessCreate(BaseModel):
    code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    module_id: str | None = None
    scope: Literal["universal", "industry", "customer"] = "universal"
    description: str | None = None
    sla_policy: str | None = None
    owner_team: str | None = Field(default=None, max_length=120)
    status: Literal["draft", "active", "archived"] = "active"
    version: str = "1.0.0"
    steps: list[ProcessStepCreate] = Field(default_factory=list)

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

    @field_validator("steps")
    @classmethod
    def steps_are_unique(cls, value: list[ProcessStepCreate]) -> list[ProcessStepCreate]:
        seqs = [step.seq for step in value]
        keys = [step.step_key for step in value]
        if len(seqs) != len(set(seqs)):
            raise ValueError("step seq must be unique")
        if len(keys) != len(set(keys)):
            raise ValueError("step_key must be unique")
        return value


class ProcessUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    module_id: str | None = None
    scope: Literal["universal", "industry", "customer"] | None = None
    description: str | None = None
    sla_policy: str | None = None
    owner_team: str | None = Field(default=None, max_length=120)
    status: Literal["draft", "active", "archived"] | None = None
    version: str | None = Field(default=None, max_length=40)
    steps: list[ProcessStepCreate] | None = None

    @field_validator("version")
    @classmethod
    def version_is_semver(cls, value: str | None) -> str | None:
        if value is None:
            return value
        parts = value.split(".")
        if len(parts) != 3 or any(not part.isdigit() for part in parts):
            raise ValueError("version must be semver like 1.0.0")
        return value

    @field_validator("steps")
    @classmethod
    def steps_are_unique(
        cls, value: list[ProcessStepCreate] | None
    ) -> list[ProcessStepCreate] | None:
        if value is None:
            return value
        seqs = [step.seq for step in value]
        keys = [step.step_key for step in value]
        if len(seqs) != len(set(seqs)):
            raise ValueError("step seq must be unique")
        if len(keys) != len(set(keys)):
            raise ValueError("step_key must be unique")
        return value


class ProcessConfigUpsert(BaseModel):
    process_id: str
    process_version_id: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    note: str | None = None
