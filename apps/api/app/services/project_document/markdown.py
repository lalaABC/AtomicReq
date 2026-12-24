"""将结构化正文转换为可直接复制的 Markdown，项目内容始终按纯文本处理。"""

from __future__ import annotations

import re
from html import escape
from typing import Any


def _inline(value: str) -> str:
    # 表格不允许原始换行。保留全角空格，避免改变编号与场景的分隔。
    line = " ".join(str(value).splitlines()).strip()
    text = escape(line, quote=False)
    return re.sub(r"([\\|\x60*~]|\[(?=[^]]*\]\())", r"\\\1", text)


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(_inline(cell) for cell in cells) + " |"


def render_markdown(document: dict[str, Any]) -> str:
    lines = ["# " + _inline(document["title"]), "", _inline(document["subtitle"]), ""]
    for section in document["sections"]:
        lines.extend(["## " + _inline(section["title"]), ""])
        for block in section["blocks"]:
            match block["type"]:
                case "heading":
                    lines.append("#" * min(6, block["level"] + 1) + " " + _inline(block["text"]))
                case "paragraph":
                    lines.append(_inline(block["text"]))
                case "bullets":
                    lines.extend("- " + _inline(item) for item in block["items"])
                case "table":
                    lines.extend([_row(block["headers"]), _row(["---"] * len(block["headers"]))])
                    lines.extend(_row(row) for row in block["rows"])
                case "mermaid":
                    lines.extend(["```mermaid", str(block["code"]).strip(), "```"])
                case _:
                    raise ValueError("无法识别的文档内容类型")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"
