"""把需求文本切成可单独判断的 Clause。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.extract.canonical_lexicon import (
    _ACTION_PREFIX,
    ACTIONS,
    _has_action,
    _strip_support,
    clean_text,
)


@dataclass
class Clause:
    text: str
    variants: list[str] = field(default_factory=list)
    split_mode: str = "none"
    note: str = ""


def _split_comma(sentence: str) -> list[str]:
    parts = [part.strip(" ，,") for part in re.split(r"[，,]", sentence)]
    parts = [part for part in parts if part]
    if len(parts) < 2:
        return [sentence]
    if all(len(part) >= 4 and _has_action(part) for part in parts):
        return parts
    return [sentence]


_CONJUNCTION = re.compile(
    r"[，,]\s*(?:并支持|并可以|并可|并且|并|且|同时|以及|支持|可(?=[\u4e00-\u9fff]))"
)


def _split_conjunction(sentence: str) -> list[str]:
    parts = [part.strip(" ，,") for part in _CONJUNCTION.split(sentence)]
    parts = [part for part in parts if part]
    if len(parts) < 2:
        return []
    if sum(1 for part in parts if _has_action(part)) >= 2:
        return parts
    return []


def _split_bare_conjunction(sentence: str) -> list[str]:
    for match in re.finditer(r"并(?=[\u4e00-\u9fff])|且(?=[\u4e00-\u9fff])", sentence):
        left = sentence[: match.start()].strip(" ，,")
        right = sentence[match.end() :].strip(" ，,")
        if len(left) < 4 or len(right) < 3:
            continue
        if _has_action(left) and _has_action(right):
            return [left, right]
    return []


def _combine_noun_action(sentence: str) -> str:
    """Turn "树形部门结构,支持编辑" into "编辑树形部门结构"."""
    match = re.match(
        r"^(?P<obj>.{2,40}?)[，,]\s*(?:支持|可|可以|并|且)?\s*(?P<verb>.{2,12})$",
        sentence,
    )
    if not match:
        return sentence
    obj = match.group("obj").strip()
    verb = match.group("verb").strip()
    if _has_action(obj) or not _has_action(verb):
        return sentence
    if len(verb) > 6 or len(obj) > 30:
        return sentence
    return f"{verb}{obj}"


def _split_verb_enum(sentence: str) -> list[str]:
    """Split verbs sharing one object, e.g. "查看和导出订单列表"."""
    base = _strip_support(sentence)
    parts = [part.strip() for part in re.split(r"、|和|及|与", base) if part.strip()]
    if len(parts) < 2:
        return []
    verbs: list[str] = []
    for part in parts[:-1]:
        if not (2 <= len(part) <= 4 and _has_action(part)):
            return []
        verbs.append(part)
    last = parts[-1]
    for _label, pattern in ACTIONS:
        match = pattern.match(last)
        if not match:
            continue
        verb = match.group(0)
        obj = last[match.end() :].strip(" 的，,；;。")
        if not obj or len(obj) > 50:
            continue
        verbs.append(verb)
        return [f"{item}{obj}" for item in verbs]
    return []


def _split_shared_object(sentence: str) -> list[str]:
    return _split_verb_enum(sentence)


def _split_enumeration(sentence: str) -> list[str]:
    match = re.match(
        r"^(?P<prefix>.*?(?:支持|可以|可|能够|实现|提供|允许|进行))"
        r"(?P<body>.+)$",
        sentence,
    )
    if not match:
        return []
    prefix = match.group("prefix").strip()
    body = match.group("body").strip(" 。；;")
    items = [item.strip(" ，,。；;和以及") for item in re.split(r"、|以及|和", body)]
    items = [item for item in items if len(item) >= 2]
    if len(items) < 2 or not all(_has_action(item) for item in items):
        return []
    return [f"{prefix}{item}" if len(item) <= 4 else item for item in items]


def _split_colon_clauses(text: str) -> list[Clause]:
    colon = re.match(r"^(?P<prefix>[^：:]{1,20})[：:](?P<body>.+)$", text)
    if not colon:
        return []
    prefix = colon.group("prefix").strip()
    items = [item.strip() for item in re.split(r"[、|｜,，]", colon.group("body")) if item.strip()]
    if len(items) < 2:
        return []
    is_action_list = (
        _ACTION_PREFIX.match(prefix) or sum(1 for item in items if _has_action(item)) >= 2
    )
    if is_action_list:
        return [
            Clause(part, split_mode="action_list", note=prefix)
            for item in items
            for part in _split_comma(item)
        ]
    return [Clause(text, variants=items, split_mode="value_list", note=prefix)]


def _split_sentence(sentence: str) -> list[Clause]:
    sentence = sentence.strip(" ，,")
    if not sentence:
        return []
    combined = _combine_noun_action(sentence)
    if combined != sentence:
        return [Clause(combined, split_mode="noun_action")]
    splitters = (
        (_split_conjunction, "conjunction"),
        (_split_bare_conjunction, "conjunction"),
        (_split_verb_enum, "verb_enum"),
        (_split_shared_object, "shared_object"),
        (_split_enumeration, "enumeration"),
        (_split_comma, "comma"),
    )
    for splitter, mode in splitters:
        parts = splitter(sentence)
        if parts and (mode != "comma" or len(parts) > 1):
            return [Clause(part, split_mode=mode) for part in parts]
    pipe_items = [part.strip() for part in re.split(r"[|｜]", sentence) if part.strip()]
    if len(pipe_items) >= 2:
        if sum(1 for part in pipe_items if _has_action(part)) >= 2:
            return [Clause(part, split_mode="pipe") for part in pipe_items]
        return [Clause(sentence, variants=pipe_items, split_mode="value_list")]
    return [Clause(sentence)]


def split_clauses(text: str) -> list[Clause]:
    text = clean_text(text)
    if not text:
        return []
    clauses: list[Clause] = []

    colon_clauses = _split_colon_clauses(text)
    if colon_clauses:
        return colon_clauses

    for sentence in re.split(r"[。；;]", text):
        clauses.extend(_split_sentence(sentence))
    return clauses
