"""需求文档的敏感内容识别与脱敏，命中结果只报类别、不回显具体值。"""

from __future__ import annotations

import re
from typing import Any

# 凭据只认明确赋值或已知令牌格式，避免把「密码登录」「修改密码」等业务短语当成秘密。
SENSITIVE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "联系方式或证件信息",
        re.compile(
            r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}|"
            r"(?<!\d)1[3-9]\d{9}(?!\d)|"
            r"(?<!\d)\d{17}[\dXx](?!\d)",
            re.I,
        ),
    ),
    (
        "登录凭据",
        re.compile(
            r"(?:Bearer\s+)[A-Za-z0-9._~-]+|"
            r"(?:sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9_]{20,})|"
            r"(?:密码|口令|密钥|令牌|Pass\w+|Secret|Token|API\s*Key)"
            r"\s*(?:[:：]\s*(?![，,；;。\s\u4e00-\u9fff])[^，,；;。\s]{5,}|"
            r"[=＝]\s*[^，,；;。\s]{5,})",
            re.I,
        ),
    ),
    (
        "内网地址",
        re.compile(
            r"localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
            r"192\.168\.\d{1,3}\.\d{1,3}",
            re.I,
        ),
    ),
)


def sensitive_kind(text: str) -> str | None:
    """只返回命中的受限内容类别，不回显具体值。"""
    for label, pattern in SENSITIVE_RULES:
        if pattern.search(text):
            return label
    return None


def _redact(value: Any) -> Any:
    """写作输入与归档快照统一处理嵌套字段，避免批注、备注或验收旁路带入敏感值。"""
    if isinstance(value, dict):
        return {k: _redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    if not isinstance(value, str):
        return value
    for _, pattern in SENSITIVE_RULES:
        value = pattern.sub("（已隐藏）", value)
    return value
