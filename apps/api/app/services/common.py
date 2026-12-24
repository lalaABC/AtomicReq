import hashlib
import json
import re
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def validate_semver(value: str) -> str:
    if not SEMVER_RE.match(value):
        raise ValueError(f"Invalid semver: {value}")
    return value


def bump_semver(value: str, level: str = "minor") -> str:
    major, minor, patch = (int(part) for part in validate_semver(value).split("."))
    if level == "major":
        return f"{major + 1}.0.0"
    if level == "minor":
        return f"{major}.{minor + 1}.0"
    if level == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ValueError(f"Unknown bump level: {level}")


HOUR_QUANTUM = Decimal("0.01")
HOURS_PER_DAY = Decimal("8")
DEFAULT_SHARED_BACKEND_FACTOR = 1.15
DEFAULT_PROMOTION_REUSE_FACTOR = 0.32


def is_confirmed_scope(record: dict) -> bool:
    return record.get("confirmed", True) is True and record.get("status", "confirmed") in (
        "approved",
        "confirmed",
        "final",
        "published",
        "active",
    )


def round_hours(value: float | int | Decimal | None) -> float:
    """Round one hour value with a single half-up rule shared by every read model."""
    if value is None:
        return 0.0
    return float(Decimal(str(value)).quantize(HOUR_QUANTUM, rounding=ROUND_HALF_UP))


def snap_to_half_hour(value: float | int | Decimal | None) -> float:
    """Snap an hour value to the nearest 0.5 using the shared half-up rule."""
    if value is None:
        return 0.0
    doubled = Decimal(str(value)) * 2
    return float(doubled.quantize(Decimal("1"), rounding=ROUND_HALF_UP)) / 2


def hours_to_days(hours: float) -> float:
    """Convert effort hours to person-days (1 person-day = 8 hours), rounded to 2 decimals."""
    if isinstance(hours, bool) or hours < 0:
        raise ValueError("hours must be a non-negative number")
    return round_hours(Decimal(str(hours)) / HOURS_PER_DAY)


def apply_shared_backend_factor(
    backend_hours: float, factor: float = DEFAULT_SHARED_BACKEND_FACTOR
) -> float:
    """Apply the multi-terminal shared-backend effort factor (default 1.15x)."""
    if isinstance(backend_hours, bool) or backend_hours < 0:
        raise ValueError("backend_hours must be a non-negative number")
    if isinstance(factor, bool) or factor <= 0:
        raise ValueError("factor must be a positive number")
    return round_hours(Decimal(str(backend_hours)) * Decimal(str(factor)))


def calculate_promotion_roi(
    original_hours: float, reuse_factor: float = DEFAULT_PROMOTION_REUSE_FACTOR
) -> dict[str, float]:
    """Calculate effort-only ROI for promoting a project asset into the standard library.

    Supports standard reuse factors such as 0.25 / 0.32 / 0.50.
    """
    if isinstance(original_hours, bool) or original_hours < 0:
        raise ValueError("original_hours must be a non-negative number")
    if isinstance(reuse_factor, bool) or not (0.0 <= reuse_factor <= 1.0):
        raise ValueError("reuse_factor must be between 0 and 1")
    orig = round_hours(original_hours)
    factor_dec = Decimal(str(reuse_factor))
    reuse_hours = round_hours(Decimal(str(orig)) * factor_dec)
    saved_hours = round_hours(Decimal(str(orig)) - Decimal(str(reuse_hours)))
    saved_days = hours_to_days(saved_hours)
    efficiency_pct = (
        round_hours((Decimal(str(saved_hours)) / Decimal(str(orig))) * Decimal("100"))
        if orig > 0
        else 0.0
    )
    return {
        "original_hours": orig,
        "reuse_factor": round_hours(reuse_factor),
        "reuse_hours": reuse_hours,
        "saved_hours": saved_hours,
        "saved_days": saved_days,
        "efficiency_pct": efficiency_pct,
    }


def normalize_estimate(estimate: dict | None) -> dict[str, float]:
    """Normalize each role value once, so row cells and subtotals use the same precision."""
    if not estimate:
        return {}
    return {
        key: round_hours(value)
        for key, value in estimate.items()
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    }


def estimate_total(estimate: dict | None) -> float:
    return round_hours(sum(normalize_estimate(estimate).values()))


def estimate_totals(estimates: Iterable[dict | None]) -> dict[str, float]:
    """Aggregate normalized role values; list/detail share this exact function."""
    totals: dict[str, float] = {}
    for estimate in estimates:
        for key, value in normalize_estimate(estimate).items():
            totals[key] = round_hours(totals.get(key, 0.0) + value)
    return totals


def normalize_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def normalize_acceptance(items: Any) -> list[dict[str, Any]]:
    """Project text and structured criteria to exportable rows without changing the source."""
    normalized = []
    for index, item in enumerate(normalize_list(items), start=1):
        criterion = dict(item) if isinstance(item, dict) else {"scenario": item}
        try:
            criterion["seq"] = int(criterion.get("seq") or index)
        except (ValueError, TypeError, OverflowError):
            criterion["seq"] = index
        criterion["scenario"] = str(
            criterion.get("scenario") or criterion.get("title") or "验收场景"
        )
        criterion["category"] = str(criterion.get("category") or "main")
        for field in ("given", "when", "then", "variant_condition"):
            value = criterion.get(field)
            criterion[field] = str(value) if value is not None else None
        normalized.append(criterion)
    return normalized


def deep_get(data: dict, path: str, default: Any = None) -> Any:
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]
    return current


def deep_set(data: dict, path: str, value: Any) -> None:
    parts = path.split(".")
    current = data
    for part in parts[:-1]:
        nxt = current.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            current[part] = nxt
        current = nxt
    current[parts[-1]] = value
