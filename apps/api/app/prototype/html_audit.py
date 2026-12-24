"""原型 HTML 审计器：标签/属性/内联脚本与样式扫描，以及卡片嵌套、壳层重复、
大屏图表容器高度、表格行数与末列操作数等结构审计。
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any

from app.prototype.html_security import (
    _ALLOWED_PICSUM_URL_RE,
    _EXTERNAL_URL_RE,
    HtmlValidationError,
    _check_css_text,
    check_script_text,
)
from app.services import guard_rules

_FORBIDDEN_TAGS = frozenset(
    {"iframe", "object", "embed", "applet", "base", "portal", "frameset", "frame"}
)
_URL_ATTRS = frozenset({"src", "href", "action", "formaction", "poster", "data", "xlink:href"})
_ECHARTS_USAGE_RE = re.compile(r"\becharts\s*\.\s*init\b|\bwindow\.echarts\b", re.I)
_ECHARTS_INIT_ID_RE = re.compile(
    r"echarts\s*\.\s*init\(\s*document\.(?:getElementById|querySelector)"
    r"\(\s*['\"]#?([A-Za-z0-9_-]+)['\"]\s*\)",
    re.I,
)
_HEIGHT_DECL_RE = re.compile(r"(?:^|[;\s])(?:min-)?height\s*:", re.I)
_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)
_ADMIN_SHELL_CLASSES = frozenset(
    {
        "admin-sidebar",
        "admin-topbar",
        "left-sidebar",
        "app-sidebar",
        "global-sidebar",
        "global-header",
        "side-nav",
        "layout-sider",
    }
)
_MOBILE_TABBAR_TOKENS = ("bottom-tabbar", "mobile-tabbar", "app-tabbar", "tabbar-fixed")


class _HtmlAuditParser(HTMLParser):
    """使用标准库 HTMLParser 审计标签、属性、内联脚本、样式、表格与 data-region。"""

    def __init__(
        self,
        *,
        channel: str = "",
        nav_hidden: bool = False,
        enforce_layout: bool = False,
    ) -> None:
        super().__init__(convert_charrefs=True)
        self.channel = channel
        self.nav_hidden = nav_hidden
        self.enforce_layout = enforce_layout
        self.regions: list[str] = []
        self._seen_regions: set[str] = set()
        self._in_script = False
        self._in_style = False
        self._script_buf: list[str] = []
        self._style_buf: list[str] = []
        self.script_texts: list[str] = []
        self.style_texts: list[str] = []
        self.has_visible_content = False
        self.has_echarts_ref = False
        self.has_fa_ref = False
        self.has_lucide_ref = False
        # 追踪开标签栈以识别 .card 嵌套
        self._open_stack: list[tuple[str, bool]] = []
        # 追踪页面元素 style/class，供大屏图表容器高度校验
        self.elements_by_id: dict[str, tuple[str, set[str]]] = {}
        # 追踪表格行数与末列操作数（仅收集提醒）
        self._tables: list[dict[str, Any]] = []
        self.table_stats: list[tuple[int, int]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in _FORBIDDEN_TAGS:
            raise HtmlValidationError("HTML_FORBIDDEN_TAG", f"禁止使用 <{lower}> 标签")
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        self._check_special_tags(lower, attr_map)
        self._check_attrs(lower, attr_map)
        classes = {c.lower() for c in attr_map.get("class", "").split() if c}
        self._check_structure_start(lower, attr_map, classes)
        if lower not in _VOID_TAGS:
            self._open_stack.append((lower, "card" in classes))
        self._track_table_start(lower, attr_map)

        elem_id = attr_map.get("id", "").strip()
        if elem_id:
            self.elements_by_id[elem_id] = (attr_map.get("style", ""), classes)

        if lower == "script":
            self._in_script = True
            self._script_buf = []
        elif lower == "style":
            self._in_style = True
            self._style_buf = []
        elif lower not in {"html", "head", "meta", "title", "link", "body"}:
            self.has_visible_content = True

    def _check_structure_start(self, tag: str, attrs: dict[str, str], classes: set[str]) -> None:
        if "card" in classes and any(is_card for _t, is_card in self._open_stack):
            raise HtmlValidationError(
                "HTML_NESTED_CARD",
                "禁止在 .card 卡片内部再嵌套 .card；请改用留白或 1px 分割线组织内部层级",
            )
        if self.channel == "admin":
            cls_str = attrs.get("class", "").lower()
            if (tag in {"aside", "nav", "header", "div"} and classes & _ADMIN_SHELL_CLASSES) or (
                tag == "aside" and "sidebar" in cls_str
            ):
                raise HtmlValidationError(
                    "HTML_SHELL_DUPLICATED",
                    "后台预览壳已自带左侧全局菜单与顶栏，页面内禁止重复绘制全局导航栏",
                )
        elif self.channel == "mobile" and not self.nav_hidden:
            cls_str = attrs.get("class", "").lower()
            if tag in {"nav", "footer", "div"} and any(
                tok in cls_str for tok in _MOBILE_TABBAR_TOKENS
            ):
                raise HtmlValidationError(
                    "HTML_SHELL_DUPLICATED",
                    "移动端预览壳已自带底部 TabBar，非独立流程页禁止再叠放底部 TabBar",
                )

    def _track_table_start(self, tag: str, attrs: dict[str, str]) -> None:
        if tag == "table":
            self._tables.append(
                {
                    "in_thead": False,
                    "in_tbody": False,
                    "rows": 0,
                    "max_last_actions": 0,
                    "cur_row_has_td": False,
                    "cur_row_actions": [],
                    "in_td": False,
                }
            )
            return
        if not self._tables:
            return
        tbl = self._tables[-1]
        if tag == "thead":
            tbl["in_thead"] = True
        elif tag == "tbody":
            tbl["in_tbody"] = True
        elif tag == "tr":
            tbl["cur_row_has_td"] = False
            tbl["cur_row_actions"] = []
        elif tag == "td":
            tbl["cur_row_has_td"] = True
            tbl["in_td"] = True
            tbl["cur_row_actions"].append(0)
        elif tbl["in_td"] and (tag in {"button", "a"} or "data-nav" in attrs):
            if tbl["cur_row_actions"]:
                tbl["cur_row_actions"][-1] += 1

    def _track_table_end(self, tag: str) -> None:
        if not self._tables:
            return
        tbl = self._tables[-1]
        if tag == "table":
            self.table_stats.append((tbl["rows"], tbl["max_last_actions"]))
            self._tables.pop()
        elif tag == "thead":
            tbl["in_thead"] = False
        elif tag == "tbody":
            tbl["in_tbody"] = False
        elif tag == "td":
            tbl["in_td"] = False
        elif tag == "tr":
            if not tbl["in_thead"] and tbl["cur_row_has_td"]:
                tbl["rows"] += 1
                if tbl["cur_row_actions"]:
                    tbl["max_last_actions"] = max(
                        tbl["max_last_actions"], tbl["cur_row_actions"][-1]
                    )

    def _check_special_tags(self, tag: str, attrs: dict[str, str]) -> None:
        if tag == "meta" and attrs.get("http-equiv", "").strip().lower() == "refresh":
            raise HtmlValidationError("HTML_FORBIDDEN_TAG", "禁止使用 meta refresh 跳转")
        if tag == "link" and attrs.get("rel", "").strip().lower() == "import":
            raise HtmlValidationError("HTML_FORBIDDEN_TAG", "禁止使用 link import")
        src = attrs.get("src", "")
        href = attrs.get("href", "")
        if tag == "script" and "/static/vendor/echarts.min.js" in src:
            self.has_echarts_ref = True
        if tag == "script" and "/static/vendor/lucide.min.js" in src:
            self.has_lucide_ref = True
        if tag == "link" and "/static/vendor/fontawesome-all.min.css" in href:
            self.has_fa_ref = True

    def _check_attrs(self, tag: str, attrs: dict[str, str]) -> None:
        for name, value in attrs.items():
            if name == "data-region" and value.strip():
                region = value.strip()
                if region not in self._seen_regions:
                    self._seen_regions.add(region)
                    self.regions.append(region)
            elif name.startswith("on"):
                check_script_text(value, f"<{tag} {name}>")
            elif name == "style":
                _check_css_text(value, f"<{tag} style>")
            elif name == "srcset":
                self._check_srcset(tag, value)
            elif name in _URL_ATTRS and _EXTERNAL_URL_RE.match(value):
                if tag == "img" and name == "src" and _ALLOWED_PICSUM_URL_RE.match(value):
                    continue
                raise HtmlValidationError(
                    "HTML_EXTERNAL_URL",
                    f"<{tag} {name}> 禁止引用外部网络或脚本链接：{value[:80]}",
                )

    def _check_srcset(self, tag: str, value: str) -> None:
        for candidate in value.split(","):
            url_part = candidate.strip().split(" ", 1)[0]
            if _EXTERNAL_URL_RE.match(url_part):
                if tag in {"img", "source"} and _ALLOWED_PICSUM_URL_RE.match(url_part):
                    continue
                raise HtmlValidationError(
                    "HTML_EXTERNAL_URL",
                    f"<{tag} srcset> 禁止引用外部链接：{url_part[:80]}",
                )

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower not in _VOID_TAGS:
            for idx in range(len(self._open_stack) - 1, -1, -1):
                if self._open_stack[idx][0] == lower:
                    del self._open_stack[idx:]
                    break
        self._track_table_end(lower)
        if lower == "script" and self._in_script:
            script_text = "".join(self._script_buf)
            check_script_text(script_text, "<script>")
            self.script_texts.append(script_text)
            self._in_script = False
            self._script_buf = []
        elif lower == "style" and self._in_style:
            css_text = "".join(self._style_buf)
            _check_css_text(css_text, "<style>")
            self.style_texts.append(css_text)
            self._in_style = False
            self._style_buf = []

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._script_buf.append(data)
        elif self._in_style:
            self._style_buf.append(data)
        elif data.strip():
            self.has_visible_content = True


def _check_chart_heights(auditor: _HtmlAuditParser, theme_css: str) -> None:
    if auditor.channel != "screen":
        return
    script_blob = "\n".join(auditor.script_texts)
    if not script_blob or not _ECHARTS_USAGE_RE.search(script_blob):
        return
    chart_ids = _ECHARTS_INIT_ID_RE.findall(script_blob)
    if not chart_ids:
        return
    css_blob = "\n".join([theme_css, *auditor.style_texts])
    for cid in chart_ids:
        info = auditor.elements_by_id.get(cid)
        if not info:
            continue
        inline_style, classes = info
        if _HEIGHT_DECL_RE.search(inline_style):
            continue
        selectors = [f"#{re.escape(cid)}", *(rf"\.{re.escape(cls)}" for cls in classes)]
        matched = any(
            re.search(rf"(?:^|[}},;\s]){sel}\b[^}}]*\b(?:min-)?height\s*:", css_blob, re.I)
            for sel in selectors
        )
        if not matched:
            raise HtmlValidationError(
                "HTML_CHART_HEIGHT_MISSING",
                f"大屏图表容器 #{cid} 缺少明确高度（height / min-height），易在网格中塌陷成空白",
            )


def _collect_table_warnings(auditor: _HtmlAuditParser) -> list[str]:
    if not auditor.table_stats:
        return []
    min_rows, max_rows = guard_rules.get_range("prototype.tableRows")
    max_actions = guard_rules.get_int("prototype.maxRowActions")
    warnings: list[str] = []
    for idx, (rows, last_actions) in enumerate(auditor.table_stats, start=1):
        if rows > 0 and (rows < min_rows or rows > max_rows):
            warnings.append(
                f"表格 #{idx} 数据行数为 {rows} 行，建议保持在 {min_rows}–{max_rows} 行"
            )
        if last_actions > max_actions:
            warnings.append(
                f"表格 #{idx} 末列单行操作按钮达 {last_actions} 个，"
                f"建议不超过 {max_actions} 个（多余项收进「更多」）"
            )
    return warnings
