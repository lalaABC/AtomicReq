"""需求文档写作硬规则：字数、句数、标题、编号与对客用语。

与 ai_document_validation 分开是因为后者已接近行数上限。
这里的每一条违反后都会把原因回传模型重写，不做静默纠正。
"""

from __future__ import annotations

import re
from typing import Any

from app.services import guard_rules

type Data = dict[str, Any]

IDENTIFIER = re.compile(r"(?<![A-Za-z0-9])(?:NFR|FR|AC|TBD)-[a-zA-Z0-9_-]+", re.I)
# 副标题里的版本/阶段标签：系统会在开篇自动插入版本修订记录。
_VERSION_TAG = re.compile(
    r"初稿|草稿|定稿|终稿|正式版|交付版|评审版|版本|"
    r"[VvRr]\d+(?:\.\d+)*|第[一二三四五六七八九十\d]+版"
)
# 系统自动插入的标题，模型手写会造成重复。
_SYSTEM_HEADING = re.compile(r"版本修订记录|页面清单|验收明细|待确认清单|追踪矩阵|工时|流程图")
# 需求强度标签：括号标注或「必须：」开头才算，「必须先选目录」这类自然语言不误伤。
_STRENGTH_TAG = re.compile(
    r"[(（【「『](?:必须|建议|可选)[)）】」』]|^\s*(?:必须|建议|可选)\s*[:：]"
)
# 客户版不得出现的内部研发视角说法。
_INTERNAL_VIEW = ("标准复用", "定制开发", "定制改造")
_INTRO_SUBSECTIONS = ("1.1", "1.2", "1.3", "1.4")
_DOMAIN_HEADINGS = ("业务联动", "关键边界", "走查与待确认")
_SENTENCE_END = re.compile(r"[。！？!?]")


def domain_points(blocks: list[Data], group: str) -> list[Data]:
    """表下必备「业务联动 / 关键边界 / 走查与待确认」三块，后两块各 2~3 条要点。"""
    low, high = guard_rules.get_range("document.domainPoints")
    found: dict[str, list[str]] = {}
    for index, block in enumerate(blocks):
        if block["type"] != "heading":
            continue
        name = next((n for n in _DOMAIN_HEADINGS if n in block["text"]), None)
        if not name or name in found:
            continue
        points = blocks[index + 1] if index + 1 < len(blocks) else None
        found[name] = points["items"] if points and points["type"] == "bullets" else []
    missing = [name for name in _DOMAIN_HEADINGS if name not in found]
    if missing:
        raise ValueError(f"{group} 表下缺少「{'」「'.join(missing)}」小标题，每张表下方三块必备")
    for name in _DOMAIN_HEADINGS[1:]:
        count = len(found[name])
        if not low <= count <= high:
            raise ValueError(f"{group} 表下「{name}」要 {low}~{high} 条要点，当前 {count} 条")
    return blocks


def _body_text(data: Data) -> str:
    """模型撰写的全部正文，不含五列表首列的功能编号。"""
    parts = [data["title"], data["subtitle"]]
    for section in data["sections"]:
        for block in section["blocks"]:
            if block["type"] == "table":
                parts.extend(block["headers"])
                parts.extend(cell for row in block["rows"] for cell in row[1:])
            elif block["type"] == "bullets":
                parts.extend(block["items"])
            else:
                parts.append(block["text"])
    parts.extend(conflict["question"] for conflict in data["conflicts"])
    return "\n".join(parts)


def _validate_text_length(text: str, label: str, max_chars: int) -> None:
    if len(text) > max_chars:
        raise ValueError(f"{label}有 {len(text)} 字，超过 {max_chars} 字上限，请拆成短要点")


def _validate_block(block: Data, max_chars: int, max_sentences: int) -> None:
    match block["type"]:
        case "heading":
            if _SYSTEM_HEADING.search(block["text"]):
                raise ValueError(f"「{block['text']}」由系统自动插入，请勿手写该标题")
        case "paragraph":
            _validate_text_length(block["text"], "段落", max_chars)
        case "bullets":
            for item in block["items"]:
                _validate_text_length(item, "要点", max_chars)
                if len(_SENTENCE_END.findall(item)) > max_sentences:
                    raise ValueError(f"要点「{item[:12]}…」超过 {max_sentences} 句，请精简")
        case "table":
            if any(_STRENGTH_TAG.search(cell) for row in block["rows"] for cell in row[1:]):
                raise ValueError(
                    "五列表不写「必须/建议/可选」等需求强度，所有纳入项均为本期开发内容"
                )


def validate_blocks(data: Data) -> None:
    """字数、句数、标题与需求强度；违反即打回重写。"""
    max_chars = guard_rules.get_int("document.paragraphMaxChars")
    max_sentences = guard_rules.get_int("document.bulletMaxSentences")
    if _VERSION_TAG.search(data["subtitle"]):
        raise ValueError("副标题不要写版本或阶段标签，系统会在开篇自动插入版本修订记录")
    for section in data["sections"]:
        for block in section["blocks"]:
            _validate_block(block, max_chars, max_sentences)


def validate_customer_wording(data: Data) -> None:
    """客户版只给业务方看：不得出现内部编号、内部研发视角说法和技术黑话。"""
    body = _body_text(data)
    if IDENTIFIER.search(body):
        raise ValueError("客户版正文不得出现 FR/AC/TBD/NFR 等英文编号，请改用业务语言描述")
    for word in _INTERNAL_VIEW:
        if word in body:
            raise ValueError(f"客户版不要出现「{word}」等内部研发视角说法")
    hit = guard_rules.find_word(body, "wordlists.jargon")
    if hit:
        raise ValueError(f"客户版正文有技术黑话「{hit}」，请改成业务语言")


def validate_intro(sections: list[Data]) -> None:
    """引言必须交代 1.1~1.4 四个子节。"""
    intro = next(section for section in sections if section["id"] == "intro")
    text = "\n".join(
        block["text"] if block["type"] in ("paragraph", "heading") else "\n".join(block["items"])
        for block in intro["blocks"]
    )
    missing = [
        number
        for number in _INTRO_SUBSECTIONS
        if not re.search(rf"(?<!\d){re.escape(number)}(?!\d)", text)
    ]
    if missing:
        raise ValueError(
            f"引言缺少 {'、'.join(missing)} 子节，请按 1.1 编写目的、1.2 本期范围与边界、"
            "1.3 关键业务术语、1.4 依据与参考资料 逐节交代"
        )
