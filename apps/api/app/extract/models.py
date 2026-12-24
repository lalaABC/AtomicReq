from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class SourceFile:
    path: str
    relative_path: str
    sha256: str
    doc_type: str
    size_bytes: int
    duplicate_of: str = ""


@dataclass
class QuoteHint:
    quote_id: str
    source_file: str
    raw_text: str
    hours_min: float | None = None
    hours_max: float | None = None
    price_min: float | None = None
    price_max: float | None = None
    currency: str = "CNY"
    confidence: float = 0.5

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Candidate:
    candidate_id: str
    source_file: str
    source_title: str
    source_type: str
    source_sha256: str
    project_hint: str
    locator_type: str
    locator_text: str
    locator: dict[str, Any]
    raw_text: str
    statement: str
    module_path: str
    terminals: list[str] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)
    req_type: str = "functional"
    modality: str = "unknown"
    rules: list[str] = field(default_factory=list)
    exclusions: list[str] = field(default_factory=list)
    acceptance_hint: list[str] = field(default_factory=list)
    content_kind: str = "unclear"
    requirement_subtype: str = "unclear"
    business_domain: str = "other"
    requirement_form: str = "unknown"
    atomicity: str = "not_applicable"
    suggested_action: str = "review"
    rule_type: str = ""
    scope: str = "universal"
    parameterized: bool = False
    parameter_clues: list[dict[str, Any]] = field(default_factory=list)
    related_process: str = ""
    related_atom: str = ""
    taxonomy_dimension: str = ""
    taxonomy_value: str = ""
    secondary_kinds: list[str] = field(default_factory=list)
    needs_review: bool = False
    confidence: float = 0.5
    match_status: str = "new"
    matched_atom_code: str = ""
    match_score: float = 0.0
    duplicate_of: str = ""
    split_index: int = 0
    review_status: str = "pending"
    review_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
