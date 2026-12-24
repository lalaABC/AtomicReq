"""变体槽位校验与五岗位工时估算。"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from app.core.errors import bad_request
from app.models import AtomVersion, RequirementVariant, VariantOption
from app.services.common import normalize_estimate, round_hours
from app.services.variant_service import merge_delta


def _declared_values(option: VariantOption) -> list[Any]:
    # options 既可能是字符串列表，也可能是 {label, value, estimate_delta} 字典列表。
    declared: list[Any] = []
    for item in option.options or []:
        if isinstance(item, dict):
            declared.append(
                item.get("value") if item.get("value") is not None else item.get("label")
            )
        else:
            declared.append(item)
    return declared


def _validate_slot_value(key: str, option: VariantOption, value: Any, declared: list[Any]) -> None:
    if option.type == "single_select" and declared and value not in declared:
        raise bad_request(
            "INVALID_VARIANT_VALUE",
            f"槽位 {key} 的取值 {value!r} 不在声明的取值域内：{declared}",
        )
    if option.type == "multi_select":
        values = value if isinstance(value, list) else [value]
        if declared:
            unknown = [item for item in values if item not in declared]
            if unknown:
                raise bad_request(
                    "INVALID_VARIANT_VALUE",
                    f"槽位 {key} 的取值 {unknown} 不在声明的取值域内：{declared}",
                )
    if option.type == "boolean" and not isinstance(value, bool):
        raise bad_request("INVALID_VARIANT_VALUE", f"槽位 {key} 要求布尔值，收到 {value!r}")
    if option.type == "number" and (isinstance(value, bool) or not isinstance(value, (int, float))):
        raise bad_request("INVALID_VARIANT_VALUE", f"槽位 {key} 要求数值，收到 {value!r}")


def validate_variant_config(
    session: Session,
    version: AtomVersion,
    variant_config: dict[str, Any] | None,
) -> None:
    """Reference-side slot contract: a reference may only fill declared variation points.

    The atom definition owns the slots (``variant_option`` with default + value
    domain); a project reference (``project_requirement``) may only select
    values inside those slots. Undeclared keys and out-of-domain values are
    rejected so that differences between references never rewrite the atom
    body silently.
    """
    config = variant_config or {}
    if not config:
        return
    options = session.exec(
        select(VariantOption).where(VariantOption.atom_version_id == version.id)
    ).all()
    by_key = {option.key: option for option in options}
    for key, value in config.items():
        option = by_key.get(key)
        if option is None:
            raise bad_request(
                "UNDECLARED_VARIANT_SLOT",
                f"引用不能填写未声明的槽位：{key}（先在该原子版本上声明 variant_option，"
                "或改为新增原子/新变体）",
            )
        if value in (None, "", False, []):
            continue
        _validate_slot_value(key, option, value, _declared_values(option))


def _validate_greenfield_estimate(raw: dict[str, Any] | None) -> dict[str, float]:
    if not raw:
        return {}
    for key, value in raw.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise bad_request("INVALID_ESTIMATE", f"工时 {key} 必须为非负数值")
    return normalize_estimate(raw)


def _apply_estimate_delta(estimate: dict[str, float], delta: dict | None) -> None:
    for key, value in (delta or {}).items():
        if isinstance(value, (int, float)):
            estimate[key] = round_hours(estimate.get(key, 0) + float(value))


def _option_delta_map(option: VariantOption) -> dict[str, dict]:
    """Options may be plain strings or {value, label, estimate_delta} objects."""
    mapping: dict[str, dict] = {}
    for item in option.options or []:
        if isinstance(item, dict) and item.get("value") is not None:
            mapping[str(item["value"])] = item.get("estimate_delta") or {}
    return mapping


def _apply_variant_delta(estimate: dict[str, float], option: VariantOption, selected: Any) -> None:
    delta_map = _option_delta_map(option)
    default = option.default_value
    defaults = set(default if isinstance(default, list) else [default])

    if isinstance(selected, list):
        if delta_map:
            for value in selected:
                if value in defaults:
                    continue
                _apply_estimate_delta(estimate, delta_map.get(str(value), {}))
        else:
            _apply_estimate_delta(estimate, option.estimate_delta)
        return

    if delta_map:
        _apply_estimate_delta(estimate, delta_map.get(str(selected), {}))
    else:
        _apply_estimate_delta(estimate, option.estimate_delta)


def compute_estimate(
    session: Session,
    version: AtomVersion,
    variant_config: dict[str, Any] | None,
    derived: RequirementVariant | None = None,
) -> dict[str, float]:
    """Base estimate + derived delta + selected variant deltas (relative to default)."""
    if derived is not None:
        merged = merge_delta(version, derived.delta)
        base = merged.get("estimate") or {}
    else:
        base = version.estimate or {}
    estimate = {key: float(value) for key, value in base.items() if isinstance(value, (int, float))}

    config = variant_config or {}
    options = session.exec(
        select(VariantOption).where(VariantOption.atom_version_id == version.id)
    ).all()
    for option in options:
        if option.key not in config:
            if option.required:
                raise bad_request(
                    "REQUIRED_VARIANT_MISSING",
                    f"Required variant is missing: {option.key}",
                )
            continue
        selected = config[option.key]
        if selected in (None, "", False, []):
            continue
        if selected == option.default_value:
            continue
        _apply_variant_delta(estimate, option, selected)
    return estimate
