"""从《页面信息结构与页面规格说明书》PDF 提取页面规格。

用法：
    python -m app.prototype.parse_spec --pdf /path/to/spec.pdf --output specs.json
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import fitz  # PyMuPDF：AtomicReq 已有依赖，替代外部 pdftotext

# 页面标题行：正文是 `A02 治理工作台`（单空格），页面清单表是
# `A02   治理工作台   …   /dashboard`（多空格）。这里都允许，靠「紧跟其后出现
# 页面编号」区分：清单表后面是其它表格行。不同 pdftotext 版本对缩进保留不同，
# 因此也允许前导空白。
PAGE_HEAD_RE = re.compile(r"^\s*([AMCT]\d{2})\s+(.+?)\s*$", re.M)
FIELD_RE = re.compile(
    r"^(页面编号|页面名称|所属模块|页面路由|使用角色|入口|页面目的|关联需求|关联页面)\s{2,}(.+)$",
    re.M,
)
SECTION_RE = re.compile(r"^(页面结构|数据与字段|操作|状态与校验|业务规则)\s*$", re.M)
NOISE_RE = re.compile(r"^\s*(第 \d+ 页 共 \d+ 页|.+页面信息结构与页面规格说明书)\s*$")


def extract_text(pdf: Path) -> str:
    """提取 PDF 文本。

    用 PyMuPDF 而不是外部 `pdftotext`：AtomicReq 已经依赖 pymupdf，部署时
    不需要再装 poppler。极少数依赖 `-layout` 缩进的表格靠下面的正则容错兜底。
    """
    with fitz.open(str(pdf)) as doc:
        return "\n".join(str(page.get_text("text")) for page in doc)


def _clean_lines(text: str) -> list[str]:
    lines = []
    for line in text.splitlines():
        if NOISE_RE.match(line):
            continue
        lines.append(line.rstrip())
    return lines


def _parse_section_rows(lines: list[str]) -> list[list[str]]:
    """把 '项目  内容' 形式的表格行解析为 [项目, 内容]，并合并 PDF 折行。"""
    rows: list[list[str]] = []
    for line in lines:
        if not line.strip():
            continue
        stripped = line.strip()
        if stripped.startswith("·"):
            rows.append(["", stripped.lstrip("· ").strip()])
            continue
        parts = re.split(r"\s{2,}", stripped, maxsplit=1)
        if len(parts) == 2:
            rows.append([parts[0].strip(), parts[1].strip()])
        elif len(parts) == 1:
            if rows and rows[-1][0] == "" and rows[-1][1]:
                rows[-1][1] += parts[0].strip()
            elif rows and _looks_like_continuation(parts[0].strip()):
                rows[-1][1] += parts[0].strip()
            else:
                rows.append(["", parts[0].strip()])
    return rows


def _looks_like_continuation(text: str) -> bool:
    """PDF 折行通常是短片段，且不以中文序号或常见字段开头。"""
    if len(text) > 18:
        return False
    return not re.match(r"^(页面|筛选|列表|统计|指标|数据|操作|状态|业务|入口|关联)", text)


def _title_near(lines: list[str], field_idx: int, page_id: str) -> str:
    """在「页面编号」字段附近找该页标题。

    PDF 分栏会把标题排到字段表**之后**（实测 A28/A32/A33/A35/A36/A40 就是这样），
    所以先往回找，再往后找；都找不到就留空，由紧随其后的「页面名称」字段补上。
    """
    for offset in range(1, 15):
        idx = field_idx - offset
        if idx < 0:
            break
        m = PAGE_HEAD_RE.match(lines[idx])
        if m and m.group(1) == page_id:
            return m.group(2).strip()
    for offset in range(1, 9):
        idx = field_idx + offset
        if idx >= len(lines):
            break
        m = PAGE_HEAD_RE.match(lines[idx])
        if m and m.group(1) == page_id:
            return m.group(2).strip()
    return ""


def parse_spec(text: str) -> list[dict]:
    lines = _clean_lines(text)

    # 以「页面编号 X」字段为锚点切分页面。
    #
    # 早期以标题行切分，但标题与字段表的先后顺序并不稳定（分栏排版会把标题
    # 排到字段之后），会导致相邻页的字段串进同一块、id 被后一页覆盖——实测
    # 少 6 页。字段行是结构化数据，作为锚点更可靠。
    starts = _page_starts(lines)

    pages: list[dict] = []
    for i, (start, page_id, title) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(lines)
        block = lines[start:end]
        pages.append(_parse_page_block(block, page_id, title))

    # 去重，保留首次出现
    seen = set()
    unique = []
    for page in pages:
        if page["id"] in seen:
            continue
        seen.add(page["id"])
        unique.append(page)
    return unique


def _page_starts(lines: list[str]) -> list[tuple[int, str, str]]:
    starts = []
    seen_ids = set()
    for idx, line in enumerate(lines):
        match = FIELD_RE.match(line.strip())
        if not match or match.group(1) != "页面编号":
            continue
        page_id = match.group(2).strip()
        if not re.fullmatch(r"[AMCT]\d{2}", page_id) or page_id in seen_ids:
            continue
        seen_ids.add(page_id)
        starts.append((idx, page_id, _title_near(lines, idx, page_id)))
    return starts


def _parse_page_block(block: list[str], page_id: str, title: str) -> dict:
    mapping = {
        "页面编号": "id",
        "页面名称": "name",
        "所属模块": "module",
        "页面路由": "route",
        "使用角色": "users",
        "入口": "entry",
        "页面目的": "purpose",
        "关联需求": "req",
        "关联页面": "related",
    }
    page = {"id": page_id, "name": title, "raw_sections": {}}
    for line in block:
        match = FIELD_RE.match(line.strip())
        if match:
            page[mapping[match.group(1)]] = match.group(2).strip()
    positions = [
        (idx, match.group(1))
        for idx, line in enumerate(block)
        if (match := SECTION_RE.match(line.strip()))
    ]
    for idx, (position, name) in enumerate(positions):
        end = positions[idx + 1][0] if idx + 1 < len(positions) else len(block)
        page["raw_sections"][name] = _parse_section_rows(block[position + 1 : end])
    sections = page["raw_sections"]
    page["layout"] = sections.get("页面结构", [])
    page["data"] = sections.get("数据与字段", [])
    page["actions"] = sections.get("操作", [])
    page["states"] = [row[1] for row in sections.get("状态与校验", []) if row[1]]
    page["rules"] = [row[1] for row in sections.get("业务规则", []) if row[1]]
    page["entry"] = [page["entry"]] if page.get("entry") else []
    return page


def main() -> None:
    parser = argparse.ArgumentParser(description="解析页面规格 PDF")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--output", default="specs.json")
    args = parser.parse_args()

    text = extract_text(Path(args.pdf))
    pages = parse_spec(text)
    Path(args.output).write_text(json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"解析出 {len(pages)} 个页面 -> {args.output}")
    from collections import Counter

    print(Counter(p["id"][0] for p in pages))


if __name__ == "__main__":
    main()
