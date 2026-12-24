"""检查模型提交的文档结构与业务引用，反馈只包含安全的章节和编号信息。"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.services import guard_rules
from app.services.ai_document_writing_rules import (
    IDENTIFIER as _IDENTIFIER,
)
from app.services.ai_document_writing_rules import (
    domain_points as _domain_points,
)
from app.services.ai_document_writing_rules import (
    validate_blocks as _validate_blocks,
)
from app.services.ai_document_writing_rules import (
    validate_customer_wording as _validate_customer_wording,
)
from app.services.ai_document_writing_rules import (
    validate_intro as _validate_intro,
)
from app.services.ai_requirement_document_source import (
    SCOPE_HEADERS,
    SECTION_OUTLINE,
    sensitive_kind,
)

type Data = dict[str, Any]
type Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
_INTERNAL_TERM = re.compile(
    r"内部评审|内部权限|权限码|五岗位|客户原话|原始对话|"
    r"原始文本|内部字段|模型日志|候选编号|"
    r"original_text|raw_text|权限标识|测试步骤",
    re.I,
)
_INTERNAL_CODE = re.compile(
    r"(?:ASM|ATOM|REQ|CAP|FL|RL|PROC|RULE|ATM)-[a-z0-9_-]+|"
    r"(?:preq|prj|run|cand|prt|prun|av|atm|bas|prev)_[a-z0-9]+|"
    r"[a-z]{1,15}_[a-f0-9]{16,32}",
    re.I,
)
# 权限码采用小写冒号形态（如 files:read），区分大小写避免误伤 SKU:/API: 等正常业务缩写。
_PERMISSION_CODE = re.compile(r"(?<![A-Za-z0-9_.-])[a-z][a-z0-9_.-]*:[a-z][a-z0-9_.:-]*")
_FORBIDDEN = re.compile(
    r"[￥¥]|人民币|报价单|合同总价|工时单价|\d+(?:\.\d+)?\s*(?:元/人天|人天|工时|[hd]\b)|"
    r"(?:总工时|工时|岗位投入).{0,10}\d+(?:\.\d+)?\s*(?:小时|天)|"
    r"客户已签字|已批准锁版|已通过验收|确认验收通过|(?<![A-Za-z])P[012]\b|"
    r"https?://|<[/!]?[a-zA-Z][^>]*>|\x60{3}|(?:^|\n)\s*#{1,6}\s|[\x00-\x08\x0b-\x1f]",
    re.I,
)


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class _Paragraph(_Record):
    type: Literal["paragraph"]
    text: Line


class _Heading(_Record):
    type: Literal["heading"]
    level: int = Field(ge=2, le=4)
    text: Line


class _Bullets(_Record):
    type: Literal["bullets"]
    items: list[Line] = Field(min_length=1)


class _Table(_Record):
    type: Literal["table"]
    headers: list[Line] = Field(min_length=1)
    rows: list[list[Line]] = Field(min_length=1)


class _Section(_Record):
    id: Line
    title: Line
    blocks: list[_Paragraph | _Heading | _Bullets | _Table] = Field(min_length=1)


class _Conflict(_Record):
    feature: Line
    question: Line


class _Document(_Record):
    title: Line
    subtitle: Line
    sections: list[_Section]
    conflicts: list[_Conflict]


def _validate_scope_rows(table: Data, features: list[Data], group_number: int) -> None:
    if table["headers"] != SCOPE_HEADERS:
        raise ValueError(f"4.{group_number} 表头必须和输入五列逐字一致")
    rows = table["rows"]
    if [row[0] for row in rows] != [f["code"] for f in features]:
        raise ValueError(f"4.{group_number} 功能编号缺失、重复或顺序错误，按输入顺序逐项列出")
    for row, feature in zip(rows, features, strict=True):
        code = feature["code"]
        # 业务人员确定的功能名称直接取自同号清单，模型无权改变。
        if not 1 <= len(feature["name"]) <= 40:
            raise ValueError(f"{code} 的清单名称无效，请核对原始需求")
        if row[1] != feature["name"] and any(row[1] == f["name"] for f in features):
            raise ValueError(f"{code} 的名称和另一行串项，请按原编号核对业务内容")
        row[1] = feature["name"]
        references = _IDENTIFIER.findall(" ".join(row[2:]))
        invalid = set(references) - set(feature["acceptance_ids"]) - {feature["pending_id"]}
        if invalid or len(references) != len(set(references)):
            raise ValueError(f"{code} 有错误或重复引用，关联编号由系统追加，正文只写业务内容")
        max_cell = guard_rules.get_int("document.acceptanceCellMaxChars")
        if len(row[4]) > max_cell:
            raise ValueError(
                f"{code} 的异常与验收请保持简明（{max_cell} 字内），完整用例由第 7 章列出"
            )
        # 对已复用的标准能力保留正式原文，避免模型撰写时重定义交付范围。
        if feature.get("is_standard") and feature["scope"]:
            row[2] = feature["scope"]
        if feature.get("is_standard") and (feature["confirmed_constraints"] or feature["rules"]):
            row[3] = "。".join(dict.fromkeys(feature["confirmed_constraints"] + feature["rules"]))


def _validate_tables(sections: list[Data], features: list[Data]) -> None:
    """以清单归属分表，允许智能体合写业务域，保留其业务叙述。"""
    groups: dict[str, list[Data]] = defaultdict(list)
    for feature in features:
        groups[feature["group"]].append(feature)
    scope = sections[3]["blocks"]
    by_code = {}
    for section in sections:
        for block in section["blocks"]:
            if block["type"] != "table":
                continue
            if section["id"] != "scope" or any(len(row) != 5 for row in block["rows"]):
                raise ValueError("只在第 4 章提交五列功能表，其他章节使用段落或列表")
            if block["headers"] != SCOPE_HEADERS:
                raise ValueError("请使用输入中的五列表头")
            for row in block["rows"]:
                if row[0] in by_code:
                    raise ValueError("第 4 章有重复功能，须一组一表且每项仅出现一次")
                by_code[row[0]] = row
    if set(by_code) != {feature["code"] for feature in features}:
        raise ValueError("第 4 章须按业务域一组一表，请核对缺失或多出的功能编号")
    sections[3]["blocks"] = _group_blocks(scope, groups, by_code)


def _group_blocks(
    scope: list[Data], groups: dict[str, list[Data]], by_code: dict[str, list[str]]
) -> list[Data]:
    order = {f["code"]: group for group, items in groups.items() for f in items}
    intro: list[Data] = []
    body: dict[str, list[Data]] = defaultdict(list)
    seen_table = False
    current = ""
    for block in scope:
        if block["type"] == "table":
            seen_table = True
            domains = {order[row[0]] for row in block["rows"]}
            current = next(iter(domains)) if len(domains) == 1 else ""
            continue
        if block["type"] == "heading":
            title = block["text"]
            domain = next((name for name in groups if name in title), None)
            if domain:
                current = domain
                if re.sub(r"^[\d.、\s]+", "", title) == domain:
                    continue
            if re.match(r"^4\.\d+[\s、.]+", title):
                block = {**block, "text": re.sub(r"^4\.\d+[\s、.]+", "", title)}
        if not seen_table and not current:
            intro.append(block)
        else:
            body[current].append(block)
    result = [*intro]
    for number, (group, items) in enumerate(groups.items(), 1):
        table = {
            "type": "table",
            "headers": SCOPE_HEADERS,
            "rows": [by_code[f["code"]] for f in items],
        }
        _validate_scope_rows(table, items, number)
        result.extend([table, *_domain_points(body[group], group)])
    if body[""]:
        result.extend([{"type": "heading", "level": 2, "text": "跨业务域说明"}, *body[""]])
    return result


# 仅拦截可能构成技术/商务承诺的量化指标，不误伤「1次」「3条」「2张」等自然量词。
_METRIC = re.compile(
    r"(?<![\d.])-?\d+(?:\.\d+)?\s*(?:%|％|毫秒|ms|秒钟?|分钟|小时|天|个月|年|周|"
    r"字节|字符|像素|千米|公里|米|元|GB|MB|KB|TB|px|QPS|TPS)",
    re.I,
)
_CN_DIGIT = str.maketrans("零一二两三四五六七八九", "01223456789")
_CN_METRIC = re.compile(
    r"(?<![一二两三四五六七八九十])([一二两三四五六七八九])\s*"
    r"(毫秒|秒钟?|分钟|小时|天|个月|年|周|字节|字符|像素|千米|公里|米|元)"
)


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _normalize_metric(token: str) -> str:
    return token.lower().replace(" ", "").replace("％", "%").replace("秒钟", "秒")


def _metrics(value: Data) -> set[str]:
    found: set[str] = set()
    for line in _strings(value):
        for token in _METRIC.findall(line):
            found.add(_normalize_metric(token))
        for digit, unit in _CN_METRIC.findall(line):
            found.add(_normalize_metric(digit.translate(_CN_DIGIT) + unit))
    return found


def _sanitize_draft(draft: Data) -> None:
    """清理段落/要点开头偶发的引用符等无害格式前缀，不因轻微排版差异直接拒稿。"""
    for section in draft["sections"]:
        for block in section["blocks"]:
            if block["type"] == "paragraph":
                block["text"] = re.sub(r"(?m)^\s*>\s*", "", block["text"]).strip()
            elif block["type"] == "bullets":
                block["items"] = [
                    re.sub(r"(?m)^\s*(?:>|[-*])\s*", "", item).strip() for item in block["items"]
                ]


def validate_customer_text(text: str) -> None:
    if _INTERNAL_TERM.search(text):
        raise ValueError("客户版含内部研发用语或过程说明等受限内容，请仅保留对客业务事实")
    if _INTERNAL_CODE.search(text):
        raise ValueError("客户版含内部编号或系统标识等受限内容，请删除并改用业务名称")
    if _PERMISSION_CODE.search(text):
        raise ValueError("客户版含权限码等受限内容，请改用业务人员能看懂的角色和操作权限说明")
    kind = sensitive_kind(text)
    if kind:
        raise ValueError(f"客户版含受限内容：检测到{kind}。请删除具体值并仅保留可对客业务事实")


def _validate_language(data: Data, payload: Data) -> None:
    # 审查所有模型文本，包括标题、表格、冲突提问。守住事实一致与对客安全底线。
    model_text = "\n".join(_strings(data))
    if _FORBIDDEN.search(model_text) or re.search(r"(?m)^#", model_text):
        raise ValueError("请去掉外部链接、原始标记、优先级代号、工时数字和未经确认的结论")
    if payload["audience"] == "customer":
        validate_customer_text(model_text)
    if _metrics(data) - _metrics(payload):
        raise ValueError("出现没有依据的数字指标，请保留项目资料中的原始数值和单位")
    valid_ids = set(payload["ids"]["fr"])
    for conflict in data["conflicts"]:
        if (
            conflict["feature"] not in valid_ids
            or not payload["prototype"]
            or _IDENTIFIER.search(conflict["question"])
        ):
            raise ValueError("冲突须来自已有原型，且须指向纳入的功能编号")
    _verify_references(data, payload)


def _verify_references(data: Data, payload: Data) -> None:
    """正文可以引用既有编号，跨功能错配和不存在的编号不能进入交付物。"""
    known = {code for group in payload["ids"].values() for code in group}
    links = {case["code"]: case["feature"] for case in payload["acceptance"]}
    links.update({n["code"]: n["feature"] for n in payload["nonFunctional"]})
    links.update({code: target for code, target, _ in payload["pending"] if target in known})
    for line in _strings(data):
        refs = set(_IDENTIFIER.findall(line))
        unknown = refs - known
        if unknown:
            raise ValueError(
                "正文出现清单之外的编号。请移除示例编号及编号区间，仅在表格首列保留功能编号。"
            )
        features = refs.intersection(payload["ids"]["fr"])
        if features and any(links[c] not in features for c in refs if c in links):
            raise ValueError("正文中需求与验收或待确认编号对应错误，请直接写业务内容。")


def _normalize_sections(draft: Data) -> None:
    """核对十个固定章节完整且无重复，并按标准目录顺序与规范标题收口，不因标点差异拒稿。"""
    expected = dict(SECTION_OUTLINE)
    sections = draft["sections"]
    ids = [s["id"] for s in sections]
    if len(ids) != len(expected) or set(ids) != set(expected):
        raise ValueError("请完整提交输入要求的九章及附录，不要缺章、重章或自创章节标识")
    by_id = {s["id"]: s for s in sections}
    draft["sections"] = [
        {**by_id[section_id], "title": title} for section_id, title in SECTION_OUTLINE
    ]


def validate_draft(data: Any, payload: Data) -> Data:
    """校验 Pi 工具的实际返回值，不能依赖模型供应商执行输入约束。"""
    try:
        draft = _Document.model_validate(data).model_dump()
    except ValidationError as exc:
        raise ValueError("章节、冲突清单或内容格式不符合提交工具要求，检查空白字段和表格") from exc
    _normalize_sections(draft)
    _sanitize_draft(draft)
    _validate_intro(draft["sections"])
    _validate_blocks(draft)
    if payload["audience"] == "customer":
        _validate_customer_wording(draft)
    _validate_language(draft, payload)
    _validate_tables(draft["sections"], payload["requirements"])
    return draft
