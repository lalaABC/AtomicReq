from __future__ import annotations

import hashlib
import re
from pathlib import Path

from app.extract.models import QuoteHint

_RANGE_HOURS = re.compile(
    r"(\d+(?:\.\d+)?)\s*[-~—–至]\s*(\d+(?:\.\d+)?)\s*(?:个)?(?:工时|人天|人日)"
)
_HOURS = re.compile(r"(?:工时|人天|人日)\s*[:：]?\s*(\d+(?:\.\d+)?)")
_TRAILING = re.compile(r"[-—]{2,}\s*(\d+(?:\.\d+)?)\s*(?:元|万)?\s*$")
_WAN = re.compile(r"(\d+(?:\.\d+)?)\s*(?:万|w|W)(?![a-zA-Z])")
_TOTAL = re.compile(r"合计\s*[:：]?\s*(\d+(?:\.\d+)?)")
_PRICE = re.compile(r"(?:报价|价格|费用)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(?:元|万)?")


def _quote_id(path: Path, raw: str) -> str:
    digest = hashlib.sha1(f"{path}|{raw}".encode()).hexdigest()[:16]
    return f"qte_{digest}"


def parse_filename_quote(path: Path, relative_path: str) -> QuoteHint | None:
    raw = path.stem
    if not raw:
        return None

    hours_min = None
    hours_max = None
    price_min = None
    price_max = None
    confidence = 0.35

    range_match = _RANGE_HOURS.search(raw)
    if range_match:
        hours_min = float(range_match.group(1))
        hours_max = float(range_match.group(2))
        confidence = 0.75
    else:
        hours_match = _HOURS.search(raw)
        if hours_match:
            hours_min = hours_max = float(hours_match.group(1))
            confidence = 0.65

    trailing = _TRAILING.search(raw)
    if trailing and hours_min is None:
        # Filenames such as "分销小程序---20.pdf" usually mean 20 hours.
        hours_min = hours_max = float(trailing.group(1))
        confidence = 0.5

    total = _TOTAL.search(raw)
    if total and hours_min is None:
        hours_min = hours_max = float(total.group(1))
        confidence = 0.45

    wan = _WAN.search(raw)
    if wan:
        price_min = price_max = float(wan.group(1)) * 10000
        confidence = max(confidence, 0.55)

    price = _PRICE.search(raw)
    if price:
        value = float(price.group(1))
        if "万" in price.group(0):
            value *= 10000
        price_min = price_max = value
        confidence = max(confidence, 0.55)

    if hours_min is None and price_min is None:
        return None
    return QuoteHint(
        quote_id=_quote_id(path, raw),
        source_file=relative_path,
        raw_text=raw,
        hours_min=hours_min,
        hours_max=hours_max,
        price_min=price_min,
        price_max=price_max,
        confidence=confidence,
    )
