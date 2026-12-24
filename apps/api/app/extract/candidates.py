"""Turn parsed fragments into classified extraction candidates. No database access."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from app.extract.classify import classify_text
from app.extract.classify_patterns import normalize_text
from app.extract.models import Candidate
from app.ingest.parsers import ParsedFragment, ParseResult

_STRUCTURAL_MODULE_PARTS = {
    "前端",
    "后端",
    "后台",
    "管理后台",
    "管理端",
    "用户端",
    "商家端",
    "平台端",
    "门店端",
    "小程序",
    "app",
    "h5",
    "pc",
    "pc端总后台",
    "pc后台",
    "画布 1",
    "sheet1",
    "sheet",
}

_DESCRIPTION_HEADERS = ("功能描述", "需求描述", "需求说明", "描述", "说明", "详细", "功能点")
_MODULE_HEADERS = ("业务", "模块", "分类", "子模块", "所属模块", "功能模块", "业务模块")


def candidate_id(source_sha256: str, locator: dict[str, Any], text: str) -> str:
    payload = json.dumps(
        {"sha": source_sha256, "locator": locator, "text": text},
        ensure_ascii=False,
        sort_keys=True,
    )
    return "cand_" + hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


def _project_hint(relative_path: str) -> str:
    parts = list(Path(relative_path).parts[:-1])
    if not parts:
        return ""
    return "/".join(parts[:3])


def _module_from_context(context: str) -> str:
    parts = [part.strip() for part in re.split(r"\s*/\s*", context or "") if part.strip()]
    filtered = [part for part in parts if part.lower() not in _STRUCTURAL_MODULE_PARTS]
    filtered = [part for part in filtered if not part.startswith("第 ") and "行" not in part]
    if not filtered:
        return ""
    return "/".join(filtered[-2:])


def _looks_like_header(header: list[str]) -> bool:
    nonempty = [value for value in header if value]
    if len(nonempty) < 2:
        return False
    keywords = ("序号", "模块", "子模块", "功能", "描述", "说明", "业务", "角色", "终端", "需求")
    return any(any(keyword in value for keyword in keywords) for value in nonempty)


def _header_indices(header: list[str], keywords: tuple[str, ...]) -> list[int]:
    indices = []
    for index, value in enumerate(header):
        text = str(value).strip()
        if any(keyword in text for keyword in keywords):
            indices.append(index)
    return indices


def _table_statement_and_module(fragment: ParsedFragment) -> tuple[str, str, str]:
    locator = fragment.locator or {}
    cells = [str(value).strip() for value in locator.get("cells") or []]
    header = [str(value).strip() for value in locator.get("header") or []]
    if not _looks_like_header(header):
        header = []
    raw_text = " | ".join(value for value in cells if value)
    if not cells:
        return fragment.text, "", raw_text

    desc_indices = _header_indices(header, _DESCRIPTION_HEADERS)
    module_indices = _header_indices(header, _MODULE_HEADERS)
    statement = ""
    if desc_indices:
        candidates = [cells[index] for index in desc_indices if index < len(cells)]
        statement = max(candidates, key=len, default="")
    if not statement and cells:
        non_numeric = [
            value for value in cells if value and not re.fullmatch(r"[0-9.\-—/]+", value)
        ]
        statement = max(non_numeric, key=len, default=cells[-1])
    module_values = []
    for index in module_indices:
        if index < len(cells) and cells[index] and cells[index] not in module_values:
            module_values.append(cells[index])
    module = "/".join(module_values)
    if not module:
        module = _module_from_context(fragment.node_path or "")
    return statement or fragment.text, module, raw_text


def build_candidate(
    *,
    fragment: ParsedFragment,
    source_file: str,
    source_title: str,
    source_type: str,
    source_sha256: str,
    project_hint: str,
) -> Candidate:
    statement, table_module, table_raw = _table_statement_and_module(fragment)
    normalized = normalize_text(statement)
    raw_text = table_raw or fragment.text
    context = fragment.node_path or ""
    module_path = table_module or _module_from_context(context)
    classification = classify_text(
        normalized,
        context=context,
        module_path=module_path,
        source_title=source_title,
    )
    locator = fragment.locator or {}
    return Candidate(
        candidate_id=candidate_id(source_sha256, locator, normalized),
        source_file=source_file,
        source_title=source_title,
        source_type=source_type,
        source_sha256=source_sha256,
        project_hint=project_hint,
        locator_type=fragment.locator_type,
        locator_text=context,
        locator=locator,
        raw_text=raw_text,
        statement=classification["statement"] or normalized,
        module_path=module_path,
        terminals=classification["terminals"],
        roles=classification["roles"],
        req_type=classification["req_type"],
        modality=classification["modality"],
        rules=classification["rules"],
        exclusions=classification["exclusions"],
        acceptance_hint=classification["acceptance_hint"],
        content_kind=classification["content_kind"],
        requirement_subtype=classification["requirement_subtype"],
        business_domain=classification["business_domain"],
        requirement_form=classification["requirement_form"],
        atomicity=classification["atomicity"],
        suggested_action=classification["suggested_action"],
        rule_type=classification["rule_type"],
        scope=classification["scope"],
        parameterized=classification["parameterized"],
        parameter_clues=classification["parameter_clues"],
        related_process=classification["related_process"],
        related_atom=classification["related_atom"],
        taxonomy_dimension=classification["taxonomy_dimension"],
        taxonomy_value=classification["taxonomy_value"],
        secondary_kinds=classification["secondary_kinds"],
        needs_review=classification["needs_review"],
        confidence=classification["confidence"],
        review_note=classification["reason"],
        duplicate_of="",
    )


def build_candidates(
    *,
    result: ParseResult,
    source_file: str,
    source_type: str,
    source_sha256: str,
) -> list[Candidate]:
    source_title = Path(source_file).stem
    project_hint = _project_hint(source_file)
    candidates: list[Candidate] = []
    seen: set[str] = set()
    for fragment in result.fragments:
        if not fragment.text and not fragment.locator.get("cells"):
            continue
        candidate = build_candidate(
            fragment=fragment,
            source_file=source_file,
            source_title=source_title,
            source_type=source_type,
            source_sha256=source_sha256,
            project_hint=project_hint,
        )
        key = normalize_text(candidate.statement)
        if not key or key in seen:
            continue
        seen.add(key)
        candidates.append(candidate)
    return candidates
