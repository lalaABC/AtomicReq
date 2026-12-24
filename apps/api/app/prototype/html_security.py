"""原型 HTML / CSS / 脚本的安全校验规则与校验异常定义。

供 `html_guard` 与 `html_audit` 共用；本模块不依赖原型包内其它模块，避免循环导入。
"""

from __future__ import annotations

import re

MAX_CSS_BYTES = 64 * 1024

_EXTERNAL_URL_RE = re.compile(r"^\s*(?:https?:|//|javascript:|vbscript:)", re.I)
_ALLOWED_PICSUM_URL_RE = re.compile(
    r"^\s*https://(?:fastly\.)?picsum\.photos/[A-Za-z0-9_./?=&%-]+\s*$", re.I
)
_CSS_EXTERNAL_URL_RE = re.compile(r"url\(\s*['\"]?\s*((?:https?:|//|javascript:)[^)'\"]+)", re.I)
_CSS_DANGER_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"@import\b", re.I), "CSS 禁止使用 @import 外部样式"),
    (re.compile(r"expression\s*\(|behavior\s*:", re.I), "CSS 禁止使用 expression/behavior"),
    (re.compile(r"</style", re.I), "CSS 内容不能包含 </style> 闭合标签"),
)
_SCRIPT_DANGER_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"\b(?:window|self|globalThis)\s*\.\s*(?:top|parent|opener)\b"
            r"|\b(?:top|parent)\s*\.\s*(?:document|location|localStorage|sessionStorage|window|postMessage)\b",
            re.I,
        ),
        "脚本禁止访问父窗口或顶层宿主对象（window.top / parent / opener）",
    ),
    (
        # 方括号索引绕过：window["top"]、globalThis['fetch']、document["cookie"] 等
        re.compile(
            r"\b(?:window|self|globalThis|top|parent)\s*\[\s*['\"](?:top|parent|opener|document"
            r"|location|localStorage|sessionStorage|indexedDB|fetch|XMLHttpRequest|WebSocket"
            r"|eval|Function|postMessage|open)['\"]\s*\]"
            r"|\bdocument\s*\[\s*['\"](?:cookie|domain|write)['\"]\s*\]",
            re.I,
        ),
        "脚本禁止用方括号索引访问父窗口、顶层宿主对象或网络/存储接口",
    ),
    (re.compile(r"\bdocument\s*\.\s*(?:cookie|domain)\b", re.I), "脚本禁止读取 Cookie 或 domain"),
    (
        re.compile(r"\b(?:localStorage|sessionStorage|indexedDB)\b", re.I),
        "脚本禁止读写浏览器持久化存储，请改用内存变量维护演示状态",
    ),
    (
        re.compile(
            r"\b(?:fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon)\s*\("
            r"|\bnew\s+(?:XMLHttpRequest|WebSocket|EventSource)\b",
            re.I,
        ),
        "脚本禁止发起网络请求（fetch / XHR / WebSocket）",
    ),
    (
        re.compile(r"\beval\s*\(|\bnew\s+Function\b|\bdocument\s*\.\s*write\s*\(", re.I),
        "脚本禁止使用 eval / new Function / document.write",
    ),
    (re.compile(r"\bimport\s*\(", re.I), "脚本禁止使用动态 import()"),
)


class HtmlValidationError(ValueError):
    """原型 HTML 或主题 CSS 未通过安全/结构校验。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def validate_theme_css(css: str) -> str:
    """校验项目共享主题 CSS；返回清理后的 CSS 文本。"""
    text = str(css or "").strip()
    if not text:
        raise HtmlValidationError("THEME_CSS_EMPTY", "主题 CSS 不能为空")
    if len(text.encode("utf-8")) > MAX_CSS_BYTES:
        raise HtmlValidationError(
            "THEME_CSS_TOO_LARGE", f"主题 CSS 超出体积上限（{MAX_CSS_BYTES // 1024} KB）"
        )
    _check_css_text(text, "theme.css")
    return text


def check_script_text(script_text: str, location: str) -> None:
    if not script_text:
        return
    for pattern, reason in _SCRIPT_DANGER_PATTERNS:
        if pattern.search(script_text):
            raise HtmlValidationError("HTML_UNSAFE_SCRIPT", f"{location}：{reason}")


def _check_css_text(css_text: str, location: str) -> None:
    if not css_text:
        return
    for pattern, reason in _CSS_DANGER_PATTERNS:
        if pattern.search(css_text):
            raise HtmlValidationError("HTML_UNSAFE_CSS", f"{location}：{reason}")
    for match in _CSS_EXTERNAL_URL_RE.finditer(css_text):
        if not _ALLOWED_PICSUM_URL_RE.match(match.group(1)):
            raise HtmlValidationError("HTML_UNSAFE_CSS", f"{location}：CSS 禁止引用外部 URL")
