"""原型 HTML 与主题 CSS 的安全校验、标准化及资源注入守卫。

1. 拦截外链（除 Picsum 白名单图片）、危险标签与越权脚本；
2. 校验 `data-region` 锚点，写入 `data-page-id`、主题样式与本地 vendor/桥接/标注脚本；
3. 提供 `strip_injected_for_edit()`，单页修订读源码时剥离服务端注入段。
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable
from html.parser import HTMLParser
from typing import Any

from app.prototype import components_guard, content_rules
from app.prototype.html_audit import (
    _ECHARTS_USAGE_RE,
    _VOID_TAGS,
    _check_chart_heights,
    _collect_table_warnings,
    _HtmlAuditParser,
)
from app.prototype.html_security import HtmlValidationError, validate_theme_css
from app.services import guard_rules

THEME_CSS_REL = "pages/theme.css"
THEME_META_NAME = "theme.json"
MAX_HTML_BYTES = 320 * 1024

ANNOTATE_SCRIPT = '<script src="/static/annotate.js"></script>'
SHELL_BRIDGE_SCRIPT = '<script src="/static/shell-bridge.js"></script>'
FONTAWESOME_LINK = '<link rel="stylesheet" href="/static/vendor/fontawesome-all.min.css">'
ECHARTS_SCRIPT = '<script src="/static/vendor/echarts.min.js"></script>'
LUCIDE_SCRIPT = '<script src="/static/vendor/lucide.min.js"></script>'

_ANNOTATE_TAG_RE = re.compile(
    r"<script\b[^>]*\bsrc\s*=\s*['\"][^'\"]*annotate\.js[^'\"]*['\"][^>]*>\s*</script>", re.I
)
_SHELL_BRIDGE_TAG_RE = re.compile(
    r"<script\b[^>]*\bsrc\s*=\s*['\"][^'\"]*shell-bridge\.js[^'\"]*['\"][^>]*>\s*</script>", re.I
)
_THEME_STYLE_RE = re.compile(r"<style\b[^>]*\bdata-proto-theme\b[^>]*>.*?</style>", re.I | re.S)
_THEME_LINK_RE = re.compile(
    r"<link\b[^>]*\bhref\s*=\s*['\"][^'\"]*theme\.css[^'\"]*['\"][^>]*/?>", re.I
)
_BODY_OPEN_RE = re.compile(r"<body\b([^>]*)>", re.I)
_HEAD_CLOSE_RE = re.compile(r"</head>", re.I)
_BODY_CLOSE_RE = re.compile(r"</body>", re.I)
_DATA_PAGE_ID_ATTR_RE = re.compile(r"""\sdata-page-id\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", re.I)
_LUCIDE_USAGE_RE = re.compile(r"\bdata-lucide\s*=|\blucide\s*\.\s*createIcons\b", re.I)
_PICSUM_IMG_TAG_RE = re.compile(r"<img\b(?![^>]*\bloading\s*=)([^>]*\bpicsum\.photos[^>]*)>", re.I)


def _head_markup(title: str) -> str:
    safe_title = html.escape(title or "原型页面", quote=True)
    return (
        '<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f"<title>{safe_title}</title>\n</head>\n"
    )


def _ensure_document_shell(raw_html: str, title: str) -> str:
    text = raw_html.strip()
    if not _BODY_OPEN_RE.search(text):
        head = _head_markup(title)
        return f'<!DOCTYPE html>\n<html lang="zh-CN">\n{head}<body>\n{text}\n</body>\n</html>\n'
    if not _HEAD_CLOSE_RE.search(text):
        head_block = _head_markup(title)
        text = _BODY_OPEN_RE.sub(lambda m: head_block + m.group(0), text, count=1)
    if "<!doctype" not in text[:64].lower():
        text = "<!DOCTYPE html>\n" + text
    return text


def _inject_body_page_id(doc: str, page_id: str) -> str:
    safe_id = html.escape(page_id, quote=True)

    def _replace(match: re.Match[str]) -> str:
        attrs = _DATA_PAGE_ID_ATTR_RE.sub("", match.group(1) or "").strip()
        prefix = f" {attrs}" if attrs else ""
        return f'<body{prefix} data-page-id="{safe_id}">'

    return _BODY_OPEN_RE.sub(_replace, doc, count=1)


def _inject_head_assets(
    doc: str, *, theme_css: str, need_fa: bool, need_echarts: bool, need_lucide: bool = False
) -> str:
    injections: list[str] = []
    if need_fa:
        injections.append(FONTAWESOME_LINK)
    if need_lucide:
        injections.append(LUCIDE_SCRIPT)
    if need_echarts:
        injections.append(ECHARTS_SCRIPT)
    if theme_css.strip():
        injections.append(f"<style data-proto-theme>\n{theme_css.strip()}\n</style>")
    if not injections:
        return doc
    block = "\n".join(injections) + "\n</head>"
    return _HEAD_CLOSE_RE.sub(lambda _: block, doc, count=1)


def _inject_annotate(doc: str) -> str:
    cleaned = _ANNOTATE_TAG_RE.sub("", doc)
    if _BODY_CLOSE_RE.search(cleaned):
        return _BODY_CLOSE_RE.sub(lambda _: f"\n{ANNOTATE_SCRIPT}\n</body>", cleaned, count=1)
    return f"{cleaned}\n{ANNOTATE_SCRIPT}\n"


def _inject_shell_bridge(doc: str) -> str:
    cleaned = _SHELL_BRIDGE_TAG_RE.sub("", doc)
    if _HEAD_CLOSE_RE.search(cleaned):
        return _HEAD_CLOSE_RE.sub(lambda _: f"\n{SHELL_BRIDGE_SCRIPT}\n</head>", cleaned, count=1)
    if _BODY_CLOSE_RE.search(cleaned):
        return _BODY_CLOSE_RE.sub(lambda _: f"\n{SHELL_BRIDGE_SCRIPT}\n</body>", cleaned, count=1)
    return f"{cleaned}\n{SHELL_BRIDGE_SCRIPT}\n"


def ensure_runtime_scripts(html_text: str) -> str:
    """幂等补齐运行期脚本（annotate + 后台壳主题桥接），供文件服务覆盖存量页面。"""
    return _inject_shell_bridge(_inject_annotate(str(html_text or "")))


def _inject_picsum_lazy(doc: str) -> str:
    return _PICSUM_IMG_TAG_RE.sub(r'<img loading="lazy"\1>', doc)


class _RegionSpanParser(HTMLParser):
    """精确定位文档中顶层 data-region="…" 元素的字符切片区间。"""

    def __init__(self, source: str) -> None:
        super().__init__(convert_charrefs=True)
        self._source = source
        self._line_starts = [0]
        for line in source.splitlines(keepends=True):
            self._line_starts.append(self._line_starts[-1] + len(line))
        self._stack: list[tuple[str, int, str | None]] = []
        self.spans: dict[str, tuple[int, int]] = {}

    def _index(self) -> int:
        lineno, offset = self.getpos()
        base = self._line_starts[lineno - 1] if 0 < lineno <= len(self._line_starts) else 0
        return base + offset

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in _VOID_TAGS:
            return
        region = ""
        for key, value in attrs:
            if key.lower() == "data-region" and value:
                region = value.strip()
                break
        self._stack.append((lower, self._index(), region or None))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        region = ""
        for key, value in attrs:
            if key.lower() == "data-region" and value:
                region = value.strip()
                break
        if region:
            start = self._index()
            raw = self.get_starttag_text() or ""
            self.spans.setdefault(region, (start, start + len(raw)))

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in _VOID_TAGS:
            return
        for idx in range(len(self._stack) - 1, -1, -1):
            open_tag, start_idx, region = self._stack[idx]
            if open_tag == lower:
                del self._stack[idx:]
                if region:
                    gt = self._source.find(">", self._index())
                    if gt != -1:
                        self.spans.setdefault(region, (start_idx, gt + 1))
                break


def extract_region_outer_html(html_text: str) -> dict[str, str]:
    """按 data-region 名称提取每个区块的完整 outerHTML。"""
    source = str(html_text or "")
    parser = _RegionSpanParser(source)
    parser.feed(source)
    parser.close()
    return {name: source[start:end] for name, (start, end) in parser.spans.items()}


def replace_region_html(html_text: str, region_name: str, new_region_html: str) -> str:
    """精确替换文档中指定 data-region 区块，未提及区块字节级保持不变。"""
    source = str(html_text or "")
    target = str(region_name or "").strip()
    if not target:
        raise HtmlValidationError("HTML_REGION_REQUIRED", "请指定要替换的 data-region 名称")
    parser = _RegionSpanParser(source)
    parser.feed(source)
    parser.close()
    span = parser.spans.get(target)
    if not span:
        existing = "、".join(parser.spans.keys()) or "无"
        raise HtmlValidationError(
            "HTML_REGION_NOT_FOUND",
            f'页面中找不到区块 data-region="{target}"（当前可用：{existing}）',
        )
    replacement = str(new_region_html or "").strip()
    rep_regions = extract_region_outer_html(replacement)
    if target not in rep_regions:
        raise HtmlValidationError(
            "HTML_REGION_MISMATCH",
            f'替换片段最外层必须保留 data-region="{target}" 属性',
        )
    start, end = span
    return f"{source[:start]}{replacement}{source[end:]}"


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def untouched_region_mismatches(prev_html: str, next_html: str, target_region: str) -> list[str]:
    """检查锁定 target_region 修订时，其他非目标 data-region 是否被篡改或删除。"""
    target = str(target_region or "").strip()
    if not target:
        return []
    prev_map = extract_region_outer_html(prev_html)
    if target not in prev_map:
        return []
    next_map = extract_region_outer_html(next_html)
    changed: list[str] = []
    for name, prev_block in prev_map.items():
        if name == target:
            continue
        next_block = next_map.get(name)
        if next_block is None or _normalize_ws(prev_block) != _normalize_ws(next_block):
            changed.append(name)
    return changed


def process_page_html(
    raw_html: str,
    *,
    page_id: str,
    title: str = "",
    theme_css: str = "",
    components_js: str = "",
    require_region: bool = True,
    allowed_page_ids: Iterable[str] | None = None,
    channel: str = "",
    nav_hidden: bool = False,
    enforce_layout: bool = False,
) -> dict[str, Any]:
    """校验、净化并注入运行所需壳层契约，返回 `{html, regions, bytes, warnings}`。"""
    source = str(raw_html or "").strip()
    if not source:
        raise HtmlValidationError("HTML_EMPTY", f"页面 {page_id} 的 HTML 内容不能为空")
    if len(source.encode("utf-8")) > MAX_HTML_BYTES:
        raise HtmlValidationError(
            "HTML_TOO_LARGE",
            f"页面 {page_id} HTML 体积超过上限（{MAX_HTML_BYTES // 1024} KB）",
        )
    if theme_css.strip():
        validate_theme_css(theme_css)
    clean_components = (
        components_guard.validate_components_js(components_js) if components_js.strip() else ""
    )

    cleaned_input = components_guard.strip_components_script(
        _THEME_LINK_RE.sub("", _THEME_STYLE_RE.sub("", _ANNOTATE_TAG_RE.sub("", source)))
    )
    auditor = _HtmlAuditParser(
        channel=channel, nav_hidden=nav_hidden, enforce_layout=enforce_layout
    )
    auditor.feed(cleaned_input)
    auditor.close()
    content_rules.check_page(
        cleaned_input,
        clean_components,
        page_id=page_id,
        allowed_page_ids=allowed_page_ids,
    )

    if not auditor.has_visible_content:
        raise HtmlValidationError("HTML_NO_CONTENT", f"页面 {page_id} 缺少可见业务内容")
    if require_region and not auditor.regions:
        raise HtmlValidationError(
            "HTML_REGION_REQUIRED",
            f"页面 {page_id} 缺少 data-region 语义区域锚点；请在主要业务区块元素"
            '（统计卡片、筛选栏、数据表格、表单区、图表面板）上添加 data-region="..." 属性',
        )
    if enforce_layout and require_region:
        min_r, max_r = guard_rules.get_range("prototype.dataRegions")
        effective_min = 1 if nav_hidden else min_r
        count = len(auditor.regions)
        if count < effective_min or count > max_r:
            raise HtmlValidationError(
                "HTML_REGION_COUNT_INVALID",
                f"页面 {page_id} 当前有 {count} 个 data-region 区块，"
                f"规范要求 {effective_min}–{max_r} 个；请拆分或合并功能区块",
            )
    _check_chart_heights(auditor, theme_css)

    doc = _inject_picsum_lazy(_ensure_document_shell(cleaned_input, title))
    doc = _inject_body_page_id(doc, page_id)
    need_echarts = bool(_ECHARTS_USAGE_RE.search(doc)) and not auditor.has_echarts_ref
    need_lucide = (
        bool(_LUCIDE_USAGE_RE.search(doc) or _LUCIDE_USAGE_RE.search(clean_components))
        and not auditor.has_lucide_ref
    )
    doc = _inject_head_assets(
        doc,
        theme_css=theme_css,
        need_fa=not auditor.has_fa_ref,
        need_echarts=need_echarts,
        need_lucide=need_lucide,
    )
    if clean_components:
        doc = components_guard.inject_components_script(doc, clean_components)
    final_html = _inject_shell_bridge(_inject_annotate(doc))
    return {
        "html": final_html,
        "regions": auditor.regions,
        "bytes": len(final_html.encode("utf-8")),
        "warnings": _collect_table_warnings(auditor),
    }


def validate_stored_page_html(content: str, *, page_id: str) -> list[str]:
    """staging 提升前二次复验落盘 HTML：安全规则 + data-page-id + annotate.js。"""
    if not content or not content.strip():
        raise HtmlValidationError("HTML_EMPTY", f"页面 {page_id} 内容为空")
    auditor = _HtmlAuditParser()
    auditor.feed(content)
    auditor.close()
    if not auditor.has_visible_content:
        raise HtmlValidationError("HTML_NO_CONTENT", f"页面 {page_id} 缺少可见内容")
    if f'data-page-id="{page_id}"' not in content:
        raise HtmlValidationError("HTML_PAGE_ID_MISSING", f"页面 {page_id} 缺少 data-page-id 锚点")
    if "/static/annotate.js" not in content:
        raise HtmlValidationError("HTML_ANNOTATE_MISSING", f"页面 {page_id} 未注入标注脚本")
    return auditor.regions


def strip_injected_for_edit(html_text: str) -> str:
    """读取页面源码供 AI 修订前，剥离服务端自动注入段，保持源码清爽。"""
    cleaned = _ANNOTATE_TAG_RE.sub("", str(html_text or ""))
    cleaned = _SHELL_BRIDGE_TAG_RE.sub("", cleaned)
    cleaned = components_guard.strip_components_script(cleaned)
    cleaned = _THEME_STYLE_RE.sub("", cleaned)
    return cleaned.strip()
