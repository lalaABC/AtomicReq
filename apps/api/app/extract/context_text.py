"""Shared text helpers and pattern tables for document hierarchy rebuild."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

_TERMINAL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("小程序", re.compile(r"小程序|微信商城|公众号商城")),
    ("APP", re.compile(r"\bAPP\b|app|安卓|android|ios|手机端|移动端|员工手机端", re.I)),
    ("H5", re.compile(r"\bH5\b|公众号|移动网页", re.I)),
    ("PDA", re.compile(r"\bPDA\b|pda|手持机|采集器", re.I)),
    ("大屏", re.compile(r"大屏|数据看板|可视化大屏")),
    ("服务端", re.compile(r"服务端|接口服务|后端服务")),
    ("PC网站", re.compile(r"PC网站|PC官网|官网|门户网站|客户端（PC")),
    (
        "PC后台",
        re.compile(r"PC后台|PC端|pc端|管理后台|后台|管理端|平台端|商家端|门店端|供应商端|总后台"),
    ),
]

_ROLE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("用户", re.compile(r"用户|买家|会员|患者|学员|顾客|客户|游客|\bC端\b|c端")),
    ("管理员", re.compile(r"管理员|平台|运营|审核员|审计员|财务|店长|老板|超级管理")),
    ("商家", re.compile(r"商家|店铺|门店|供应商|商户|代理商|合伙人|经纪人")),
    ("员工", re.compile(r"员工|师傅|教师|医生|护士|店员|司机|骑手|业务员|销售|审批人|发起人")),
    ("企业", re.compile(r"企业|公司")),
]

_HEADING_PATTERN = re.compile(r"^(?:Heading|标题)\s*([1-6])$", re.I)
_SHEET_TITLE = re.compile(r"^(?:sheet|工作表)\s*\d*$", re.I)
_LOCATOR_TITLE = re.compile(
    r"^(?:第\s*\d+\s*(?:页|行|段)(?:\s*/\s*块\s*\d+)?|段落\s*\d+|块\s*\d+|"
    r"sheet\s*\d+|工作表\s*\d*)$",
    re.I,
)
_HEADER_ROW = re.compile(r"模块|功能|需求|描述|说明|序号|备注|终端|角色|优先级|编号|名称")
_SENTENCE_MARK = re.compile(r"[，。；;：:！？!?]")


@dataclass
class Context:
    candidate_id: str
    source_file: str
    path: list[str]
    source: str
    confidence: float

    def row(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "source_file": self.source_file,
            "path": self.path,
            "source": self.source,
            "confidence": round(self.confidence, 3),
        }


def _clean_title(text: str) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip(" /｜|")
    return text[:120]


def _meaningful_path(path: Iterable[str]) -> list[str]:
    cleaned: list[str] = []
    for item in path:
        title = _clean_title(item)
        if not title or _LOCATOR_TITLE.match(title) or _SHEET_TITLE.match(title):
            continue
        if re.fullmatch(r"\d+(?:\.\d+)*", title):
            continue
        if title not in cleaned:
            cleaned.append(title)
    return cleaned


def _terminal(text: str) -> str:
    for label, pattern in _TERMINAL_PATTERNS:
        if pattern.search(text):
            return label
    return ""


def _role(text: str) -> str:
    for label, pattern in _ROLE_PATTERNS:
        if pattern.search(text):
            return label
    return ""


def _context_from_path(
    candidate_id: str,
    source_file: str,
    path: Iterable[str],
    source: str,
    confidence: float,
) -> Context:
    return Context(
        candidate_id=candidate_id,
        source_file=source_file,
        path=_meaningful_path(path),
        source=source,
        confidence=confidence,
    )
