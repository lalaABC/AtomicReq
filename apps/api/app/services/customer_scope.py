import re
from collections.abc import Iterable
from typing import Any

from app.services.common import is_confirmed_scope
from app.services.customer_private import _collect_private_text

_PRIVATE_TEXT = re.compile(
    r"待(?:客户|业务|进一步|最终|双方)?(?:答复|明确|确认|补充|定)|有待|尚未|未确认|待办|暂定|"
    r"需(?:要)?(?:客户|业务|进一步|双方)确认|原话|原始文本|客户说|内部|候选|权限对象|权限规则|"
    r"[?？]|\b(?:TODO|TBD|pending|candidate|permission|permissions|original_text|run_id|candidate_id)\b|"
    r"(?<![a-z\d_])(?:REQ|ASM|CAP|RL|FL|PRJ|P|R)-[A-Z\d_-]+|"
    r"(?:prj|preq|req|av|atm|run|cand|prev|bas|prt|aar|aac)_[a-z\d]+|"
    r"[a-z]{2,12}_[0-9a-f]{16,32}|"
    r"[a-z_][a-z\d_.-]*:[a-z_][a-z\d_.:-]*|[{}]",
    re.IGNORECASE,
)
_TERM_METADATA = {
    "visibility",
    "confirmed",
    "status",
    "internal",
    "type",
    "kind",
    "category",
    "rule_type",
    "key",
    "required",
    "revision",
}
_PUBLIC_TYPES = {
    "field",
    "text",
    "string",
    "number",
    "boolean",
    "date",
    "select",
    "enum",
    "rule",
    "constraint",
    "validation",
    "main",
    "exception",
    "boundary",
    "nfr",
}


def public_text(value: Any, private: Iterable[str] = ()) -> str:
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if _PRIVATE_TEXT.search(value) or any(
        secret and (secret in value or (len(value) >= 4 and value in secret)) for secret in private
    ):
        return ""
    return value


def _confirmed(record: dict) -> bool:
    return (
        record.get("visibility", "public") in ("public", "customer", "external")
        and is_confirmed_scope(record)
        and record.get("internal") is not True
        and record.get("source") not in ("candidate", "proposed", "raw", "permission")
    )


def _external(record: dict, keys: tuple[str, ...]) -> bool:
    return (
        _confirmed(record)
        and record.keys() <= _TERM_METADATA.union(keys)
        and all(
            isinstance(record[key], str) and record[key].lower() in _PUBLIC_TYPES
            for key in ("kind", "type", "rule_type", "category")
            if key in record
        )
    )


def _texts(values: Any, keys: tuple[str, ...], private: tuple[str, ...]) -> list[str]:
    result = []
    for value in values if isinstance(values, list) else [values]:
        if isinstance(value, dict):
            if not _external(value, keys):
                continue
            value = next((value[key] for key in keys if isinstance(value.get(key), str)), "")
        if isinstance(value, str):
            if re.search(r"原话|原始文本|客户说", value) or any(
                secret in value for secret in private if secret
            ):
                continue
            for part in re.split(r"[；;\n]+", value):
                if text := public_text(part, private):
                    result.append(text)
    return list(dict.fromkeys(result))


def private_values(item: dict) -> tuple[str, ...]:
    private = set()

    def collect(node):
        if isinstance(node, list):
            for child in node:
                collect(child)
        elif isinstance(node, dict):
            for key, value in node.items():
                if isinstance(value, str) and value:
                    _collect_private_text(value, key, private)
                else:
                    collect(value)

    collect(item)
    return tuple(private)


def _rule_identity(key: Any, text: str) -> tuple[str, str]:
    if isinstance(key, str) and key:
        return "key", key
    label = re.match(r"^([^：:]+)[：:]", text)
    if label:
        return "label", label[1]
    polarity = re.search(r"不允许|不可以|不得|禁止|允许|可以", text)
    if polarity:
        return "policy", text[: polarity.start()] + "|" + text[polarity.end() :]
    return "text", text


def _resolved_rules(entries: list, private: tuple[str, ...]) -> list[str]:
    decisions = {}
    for entry in entries:
        metadata = entry if isinstance(entry, dict) else {}
        key = metadata.get("key")
        revision = metadata.get("revision", 0)
        if type(revision) is not int:
            continue
        rank = (metadata.get("status") == "final", revision)
        for text in _texts(entry, ("description", "statement", "name"), private):
            if re.fullmatch(r"[a-z][a-z0-9_]*", text):
                continue
            identity = _rule_identity(key, text)
            previous = decisions.get(identity)
            if previous is None or rank > previous[0]:
                decisions[identity] = rank, {text}
            elif rank == previous[0]:
                previous[1].add(text)
    return [next(iter(terms)) for _, terms in decisions.values() if len(terms) == 1]


def confirmed_terms(item: dict, private: tuple[str, ...]) -> tuple[list[str], list[str]]:
    project_rules = item.get("project_rules") or []
    version = item.get("atom_version") or {}
    direct = [entry for entry in project_rules if isinstance(entry, str)]
    rules = direct or version.get("rules") or []
    fields = []
    for kind in ("agent_assembly_confirmation", "prototype_fields"):
        latest = {}
        for entry in project_rules:
            if isinstance(entry, dict) and entry.get("kind") == kind and _confirmed(entry):
                identity = (entry.get("prototype_id"), entry.get("page_id"))
                if not all(part is None or isinstance(part, str) for part in identity):
                    continue
                previous = latest.get(identity, {})
                revision = entry.get("revision", 0)
                if type(revision) is int and revision >= previous.get("revision", 0):
                    latest[identity] = entry
        selected_fields, selected_rules = [], []
        for block in latest.values():
            selected_fields.extend(_texts(block.get("fields"), ("label", "name"), private))
            for key in ("constraints", "rules"):
                values = block.get(key) or []
                selected_rules.extend(values if isinstance(values, list) else [values])
        if any("fields" in block for block in latest.values()):
            fields = selected_fields
        if any(block.get("rules") or block.get("constraints") for block in latest.values()):
            rules = selected_rules
    return list(dict.fromkeys(fields)), _resolved_rules(rules, private)


def _acceptance_lines(item: dict, version: dict, private: tuple[str, ...]) -> list[str]:
    lines: list[str] = []
    for criterion in item.get("acceptance_overrides") or version.get("acceptance") or []:
        if isinstance(criterion, str):
            if text := public_text(criterion, private):
                lines.append("验收：" + text)
        elif isinstance(criterion, dict) and _external(
            criterion, ("scenario", "given", "when", "then", "seq")
        ):
            parts = []
            for key, label in [
                ("scenario", ""),
                ("given", "前提："),
                ("when", "动作："),
                ("then", "预期："),
            ]:
                if not criterion.get(key):
                    continue
                text = public_text(criterion[key], private)
                if not text:
                    break
                parts.append(label + text)
            else:
                if parts:
                    lines.append("验收：" + "　".join(parts))
    return lines


def customer_scope(item: dict, private: tuple[str, ...] = ()) -> list[str]:
    private = (*private, *private_values(item))
    version = item.get("atom_version") or {}
    lines = _texts(version.get("statement") or item.get("description"), (), private)
    fields, rules = confirmed_terms(item, private)
    for label, values in [
        ("字段", fields),
        ("约束", rules),
        ("排除项", _texts(item.get("exclusions"), ("description",), private)),
    ]:
        if values:
            lines.append(label + "：" + "；".join(dict.fromkeys(values)))
    lines.extend(_acceptance_lines(item, version, private))
    return lines
