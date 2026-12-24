from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

ActionKey = Literal[
    "export",
    "view_list",
    "view_detail",
    "edit",
    "change_status",
    "create",
    "delete",
    "import",
    "approve",
    "notify",
    "sync",
    "pay",
    "refund",
]
TemplateStatus = Literal["draft", "active", "archived"]


class CapabilityTemplateBase(BaseModel):
    code: str = Field(min_length=3, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    action_key: ActionKey
    category: str = Field(default="general", max_length=40)
    description: str | None = None
    owner_team: str | None = Field(default=None, max_length=120)
    status: TemplateStatus = "draft"
    version: str = Field(default="1.0.0", max_length=40)
    module_path: str = Field(default="通用/能力模板", max_length=200)
    object_schema: dict[str, Any] = Field(default_factory=dict)
    role_schema: dict[str, Any] = Field(default_factory=dict)
    terminal_schema: dict[str, Any] = Field(default_factory=dict)
    config_schema: dict[str, Any] = Field(default_factory=dict)
    default_config: dict[str, Any] = Field(default_factory=dict)
    acceptance_template: list[dict[str, Any]] = Field(default_factory=list)
    estimate_model: dict[str, Any] = Field(default_factory=dict)
    rule_slots: list[dict[str, Any]] = Field(default_factory=list)
    process_slots: list[dict[str, Any]] = Field(default_factory=list)
    intent_patterns: list[str] = Field(default_factory=list)
    examples: list[str] = Field(default_factory=list)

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

    @field_validator("config_schema")
    @classmethod
    def config_schema_is_object(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("config_schema is required")
        if value.get("type") != "object":
            raise ValueError("config_schema.type must be 'object'")
        properties = value.get("properties")
        if not isinstance(properties, dict) or not properties:
            raise ValueError("config_schema.properties must be a non-empty object")
        required = value.get("required", [])
        if not isinstance(required, list) or any(item not in properties for item in required):
            raise ValueError("config_schema.required must reference declared properties")
        return value

    @field_validator("acceptance_template")
    @classmethod
    def acceptance_has_scenario(cls, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not value:
            raise ValueError("acceptance_template must contain at least one criterion")
        for item in value:
            if not isinstance(item, dict) or not (item.get("scenario") or item.get("then")):
                raise ValueError("each acceptance_template item needs scenario or then")
        return value

    @field_validator("estimate_model")
    @classmethod
    def estimate_is_numeric(cls, value: dict[str, Any]) -> dict[str, Any]:
        def _check(node: Any, path: str) -> None:
            if isinstance(node, dict):
                for key, child in node.items():
                    _check(child, f"{path}.{key}")
            elif isinstance(node, (int, float)):
                if node < 0:
                    raise ValueError(f"{path} must be >= 0")
            else:
                raise ValueError(f"{path} must be numeric")

        if not value:
            raise ValueError("estimate_model is required")
        _check(value, "estimate_model")
        return value


class CapabilityTemplateCreate(CapabilityTemplateBase):
    pass


class CapabilityTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    action_key: ActionKey | None = None
    category: str | None = Field(default=None, max_length=40)
    description: str | None = None
    owner_team: str | None = Field(default=None, max_length=120)
    status: TemplateStatus | None = None
    version: str | None = Field(default=None, max_length=40)
    module_path: str | None = Field(default=None, max_length=200)
    object_schema: dict[str, Any] | None = None
    role_schema: dict[str, Any] | None = None
    terminal_schema: dict[str, Any] | None = None
    config_schema: dict[str, Any] | None = None
    default_config: dict[str, Any] | None = None
    acceptance_template: list[dict[str, Any]] | None = None
    estimate_model: dict[str, Any] | None = None
    rule_slots: list[dict[str, Any]] | None = None
    process_slots: list[dict[str, Any]] | None = None
    intent_patterns: list[str] | None = None
    examples: list[str] | None = None

    @field_validator("version")
    @classmethod
    def version_is_semver(cls, value: str | None) -> str | None:
        if value is None:
            return value
        return CapabilityTemplateBase.version_is_semver(value)

    @field_validator("config_schema")
    @classmethod
    def config_schema_is_object(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is None:
            return value
        return CapabilityTemplateBase.config_schema_is_object(value)

    @field_validator("acceptance_template")
    @classmethod
    def acceptance_has_scenario(
        cls, value: list[dict[str, Any]] | None
    ) -> list[dict[str, Any]] | None:
        if value is None:
            return value
        return CapabilityTemplateBase.acceptance_has_scenario(value)

    @field_validator("estimate_model")
    @classmethod
    def estimate_is_numeric(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is None:
            return value
        return CapabilityTemplateBase.estimate_is_numeric(value)


class AtomCapabilityBindingCreate(BaseModel):
    atom_id: str
    template_id: str
    template_version_id: str | None = None
    object_type: str = ""
    object_label: str | None = None
    slot_values: dict[str, Any] = Field(default_factory=dict)
    is_primary: bool = True
    confidence: float = Field(default=0.5, ge=0, le=1)
    source: str = "rule"


class AtomCapabilityBindingUpdate(BaseModel):
    object_label: str | None = None
    slot_values: dict[str, Any] | None = None
    is_primary: bool | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    status: Literal["proposed", "active", "rejected"] | None = None
    review_status: Literal["pending", "approved", "rejected"] | None = None
    review_note: str | None = None


class BindingReviewRequest(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = None


class AssemblyIntent(BaseModel):
    action: str = Field(min_length=1)
    object: str = Field(min_length=1)
    module: str | None = None
    terminal: str | None = None
    role: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    permissions: list[str] = Field(default_factory=list)
    rules: list[str] = Field(default_factory=list)
    text: str | None = None


class AssemblyRunCreate(BaseModel):
    project_id: str | None = None
    text: str = ""
    intent: AssemblyIntent | None = None
    idempotency_key: str | None = Field(default=None, max_length=120)


class AssemblyChatRequest(BaseModel):
    project_id: str
    message: str = Field(min_length=1)
    idempotency_key: str | None = Field(default=None, max_length=120)
    model: str | None = None


class AssemblyReviewRequest(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = None
    slot_values: dict[str, str] = Field(default_factory=dict)
    code: str | None = Field(default=None, min_length=2, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    priority: str = "P1"
    force: bool = False
    # 驳回时可勾选「记入项目红线：本期明确不做」，勾选后自动沉淀 exclusion 记忆。
    exclude_from_scope: bool = False
