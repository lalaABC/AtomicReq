"""智能体硬规则阈值与词表（单一事实源）。

默认值在 apps/agents/shared/guard-rules.default.json（Python 与 Node 共用）；
后台「智能体中心 → 硬规则」保存的覆盖值在 AI_CONFIG_DIR/guard-rules.json，
只记录与默认值不同的键。服务端校验与注入提示词的「当前生效的硬规则」都读这里，
提示词正文不再写死数值。
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from app.prototype import paths
from app.services.ai_config_store import _read_json, _write_json
from app.services.ai_config_validation import ConfigError

DEFAULT_PATH = paths.AGENT_CODE_DIR / "shared" / "guard-rules.default.json"
OVERRIDE_PATH = paths.AI_CONFIG_DIR / "guard-rules.json"

MAX_LIST_ITEMS = 200
MAX_LIST_ITEM_CHARS = 40

# 「数字 + 元/万元/块钱」；排除「3单元」「5元件」这类误报。
AMOUNT_RE = re.compile(r"(?<![\d.])\d[\d,]*(?:\.\d+)?\s*(?:万元|块钱|元)(?![素组件数据])")


@lru_cache(maxsize=1)
def _default() -> dict[str, Any]:
    return json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))


def items() -> list[dict[str, Any]]:
    return list(_default()["items"])


def _item(key: str) -> dict[str, Any]:
    for item in items():
        if item["key"] == key:
            return item
    raise KeyError(f"未知的硬规则配置项：{key}")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_int(item: dict[str, Any], value: Any) -> int:
    label = item["label"]
    if not _is_int(value):
        raise ConfigError(f"「{label}」必须是整数")
    if not item["min"] <= value <= item["max"]:
        raise ConfigError(f"「{label}」必须在 {item['min']}~{item['max']} 之间")
    return value


def _validate_range(item: dict[str, Any], value: Any) -> dict[str, int]:
    label = item["label"]
    if not isinstance(value, dict) or set(value) != {"min", "max"}:
        raise ConfigError(f"「{label}」必须同时给出最小值和最大值")
    low, high = value["min"], value["max"]
    if not (_is_int(low) and _is_int(high)):
        raise ConfigError(f"「{label}」的最小值和最大值必须是整数")
    if low > high or low < item["min"] or high > item["max"]:
        raise ConfigError(
            f"「{label}」的最小值不能大于最大值，且都在 {item['min']}~{item['max']} 之间"
        )
    return {"min": low, "max": high}


def _validate_list(item: dict[str, Any], value: Any) -> list[str]:
    label = item["label"]
    if not isinstance(value, list):
        raise ConfigError(f"「{label}」必须是词表")
    cleaned: list[str] = []
    for entry in value:
        word = str(entry or "").strip()
        if not word:
            continue
        if len(word) > MAX_LIST_ITEM_CHARS:
            raise ConfigError(f"「{label}」里的「{word[:10]}…」超过 {MAX_LIST_ITEM_CHARS} 字")
        if word not in cleaned:
            cleaned.append(word)
    if len(cleaned) > MAX_LIST_ITEMS:
        raise ConfigError(f"「{label}」最多 {MAX_LIST_ITEMS} 个词")
    return cleaned


_VALIDATORS = {"int": _validate_int, "range": _validate_range, "list": _validate_list}


def _validate(item: dict[str, Any], value: Any) -> Any:
    validator = _VALIDATORS.get(item["type"])
    if validator is None:
        raise ConfigError(f"「{item['label']}」的配置类型未知：{item['type']}")
    return validator(item, value)


def _overrides() -> dict[str, Any]:
    try:
        return _read_json(OVERRIDE_PATH, {})
    except ConfigError:
        # 覆盖文件被改坏时按默认值运行，不让智能体因此起不来。
        return {}


def load() -> dict[str, Any]:
    """默认值叠加后台覆盖；覆盖文件里非法的值忽略并回退默认。"""
    base = _default()["values"]
    values = {key: _validate(_item(key), value) for key, value in base.items()}
    for key, value in _overrides().items():
        if key not in base:
            continue
        try:
            values[key] = _validate(_item(key), value)
        except ConfigError:
            continue
    return values


def get_int(key: str) -> int:
    return int(load()[key])


def get_range(key: str) -> tuple[int, int]:
    value = load()[key]
    return int(value["min"]), int(value["max"])


def get_list(key: str) -> list[str]:
    return list(load()[key])


def describe() -> list[dict[str, Any]]:
    """后台表单用：每项的元信息、当前生效值与默认值。"""
    values = load()
    defaults = _default()["values"]
    return [
        {**item, "value": values[item["key"]], "default": defaults[item["key"]]} for item in items()
    ]


def update(values: dict[str, Any]) -> list[dict[str, Any]]:
    """整体校验后落盘；与默认值相同的键不写进覆盖文件。"""
    if not isinstance(values, dict):
        raise ConfigError("提交内容必须是配置项键值对")
    defaults = _default()["values"]
    overrides = {k: v for k, v in _overrides().items() if k in defaults}
    for key, value in values.items():
        if key not in defaults:
            raise ConfigError(f"未知的硬规则配置项：{key}")
        checked = _validate(_item(key), value)
        if checked == defaults[key]:
            overrides.pop(key, None)
        else:
            overrides[key] = checked
    _write_json(OVERRIDE_PATH, overrides)
    return describe()


def find_word(text: str, key: str) -> str | None:
    """返回文本里第一个命中的词表词（不区分大小写）；没有则 None。

    纯英文词按字母边界匹配，避免 "API" 误伤 "capital"。
    """
    lowered = text.lower()
    for word in get_list(key):
        target = word.lower()
        if target.isascii() and target.isalpha():
            if re.search(rf"(?<![a-z]){re.escape(target)}(?![a-z])", lowered):
                return word
        elif target in lowered:
            return word
    return None


def find_currency(text: str) -> str | None:
    """返回文本里第一处货币金额或货币禁用词；没有则 None。"""
    match = AMOUNT_RE.search(text)
    if match:
        return match.group(0)
    return find_word(text, "wordlists.currency")


# 个人敏感信息：手机号、身份证号、邮箱、银行卡号。
PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("手机号", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("身份证号", re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")),
    ("邮箱", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("银行卡号", re.compile(r"(?<!\d)\d{16,19}(?!\d)")),
)


def find_pii(text: Any) -> str | None:
    """返回文本里第一处个人敏感信息；没有则 None。"""
    for label, pattern in PII_PATTERNS:
        match = pattern.search(str(text or ""))
        if match:
            return f"{label}「{match.group(0)}」"
    return None


def problems_to_message(problems: list[str]) -> str:
    return "；".join(problems)


ESTIMATE_ROLE_LABELS = {
    "product": "产品",
    "design": "设计",
    "frontend": "前端",
    "backend": "后端",
    "test": "测试",
}


def estimate_problems(raw: Any) -> list[str]:
    """模型给的五岗位工时是否合规；返回问题清单，空表示通过。"""
    if not isinstance(raw, dict):
        return ["缺少五个岗位的工时"]
    problems: list[str] = []
    total = 0.0
    for role, label in ESTIMATE_ROLE_LABELS.items():
        value = raw.get(role)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            problems.append(f"{label}岗位工时必须是非负数字")
        else:
            total += value
    low, high = get_range("estimate.featureHours")
    if not problems and not low <= total <= high:
        problems.append(f"五个岗位合计 {total:g} 小时，必须在 {low}~{high} 小时之间")
    return problems


_CODE_RE = re.compile(r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")
_MODULE_PATH_RE = re.compile(r"[^/\s]+/[^/\s]+")
_GROWTH_REQUIRED = (
    ("code", "建议编码"),
    ("name", "资产名称"),
    ("statement", "标准功能描述"),
    ("module_path", "模块路径"),
    ("sanitized_text", "脱敏后的需求原文"),
    ("reply", "给复核人的说明"),
)


def _texts(value: Any) -> list[str]:
    return [str(item).strip() for item in value or [] if str(item).strip()]


def _pii_problems(fields: Iterable[tuple[str, Any]]) -> list[str]:
    problems: list[str] = []
    for label, text in fields:
        hit = find_pii(text)
        if hit:
            problems.append(f"{label}里还有{hit}，必须换成脱敏后的说法")
    return problems


def _growth_format_problems(data: dict[str, Any], promotion_types: Iterable[str]) -> list[str]:
    problems: list[str] = []
    for key, label in _GROWTH_REQUIRED:
        if not str(data.get(key) or "").strip():
            problems.append(f"{label}不能为空")
    code = str(data.get("code") or "").strip()
    if code and not _CODE_RE.fullmatch(code):
        problems.append("建议编码只能由大写字母、数字和短横线组成")
    module_path = str(data.get("module_path") or "").strip()
    if module_path and not _MODULE_PATH_RE.fullmatch(module_path):
        problems.append("模块路径必须写成「业务域/模块」两段")
    if str(data.get("promotion_type") or "").strip() not in set(promotion_types):
        problems.append(f"入库类型必须是：{'、'.join(promotion_types)}")
    return problems


def _growth_link_problems(data: dict[str, Any], known_codes: Iterable[str]) -> list[str]:
    problems: list[str] = []
    acceptance = _texts(data.get("acceptance"))
    min_count = get_int("growth.acceptanceMinCount")
    if len(acceptance) < min_count:
        problems.append(f"验收标准至少 {min_count} 条，当前 {len(acceptance)} 条")
    promotion_type = str(data.get("promotion_type") or "").strip()
    similar = str(data.get("similar_atom_code") or "").strip()
    if similar and similar not in set(known_codes):
        problems.append(f"相似标准功能编码 {similar} 不在参考清单里，严禁编造；没有命中就留空")
    if promotion_type == "feature_variant" and not similar:
        problems.append(
            "判为已有功能变体时必须填参考清单里的相似标准功能编码；没有命中就改判为新功能"
        )
    if promotion_type != "feature_variant" and similar:
        problems.append("只有判为已有功能变体时才填相似标准功能编码")
    return problems


def growth_problems(
    data: dict[str, Any], known_codes: Iterable[str], promotion_types: Iterable[str]
) -> list[str]:
    """资产成长草案是否合规；返回问题清单，空表示通过。

    known_codes 是服务端召回的相似标准功能编码，变体只能挂这里面的。
    """
    acceptance = _texts(data.get("acceptance"))
    questions = _texts(data.get("questions"))
    fields = [
        ("资产名称", data.get("name")),
        ("标准功能描述", data.get("statement")),
        ("脱敏后的需求原文", data.get("sanitized_text")),
        ("给复核人的说明", data.get("reply")),
        *((f"验收标准第 {i} 条", item) for i, item in enumerate(acceptance, 1)),
        *((f"待确认问题第 {i} 条", item) for i, item in enumerate(questions, 1)),
    ]
    return [
        *_growth_format_problems(data, promotion_types),
        *_growth_link_problems(data, known_codes),
        *_pii_problems(fields),
    ]
