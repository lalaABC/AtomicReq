"""原型内容的业务硬规则：文案与媒体不许糊弄，违反就整页打回让模型重写。

与 html_guard 的安全校验分工：那边管「安不安全」，这里管「内容对不对」。
词表读 guard_rules（单一事实源），图标名以本地离线 Lucide 包导出的为准。
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache
from typing import NoReturn

from app.prototype import paths
from app.prototype.html_security import HtmlValidationError
from app.services import guard_rules

LUCIDE_VENDOR_PATH = paths.STATIC_DIR / "vendor" / "lucide.min.js"

# Emoji 与表情符号；★☆✓✔✗✘☑☐ 这类纯文本符号不算。
_EMOJI_RE = re.compile(
    "[\\U0001F000-\\U0001FAFF\\U0001F1E6-\\U0001F1FF\\uFE0F\\u2600-\\u27BF\\u2B00-\\u2BFF]"
)
_TEXT_SYMBOLS = frozenset("★☆✓✔✗✘☑☐")

_LUCIDE_ATTR_RE = re.compile(r"data-lucide\s*=\s*[\"']([^\"']*)[\"']", re.I)
_NAV_ATTR_RE = re.compile(r"data-nav\s*=\s*[\"']([^\"']*)[\"']", re.I)
_NAV_CALL_RE = re.compile(r"protoNav\(\s*[\"']([^\"']*)[\"']")
_FAKE_TOAST_NAV_RE = re.compile(
    r"toast\s*\(\s*['\"][^'\"]*(?:已跳转|跳转至|跳转到|即将跳转|正在前往|前往[^'\"]{0,12}页|进入[^'\"]{0,12}页)[^'\"]*['\"]\s*\)",
    re.I,
)
_PICSUM_URL_RE = re.compile(r"https?://(?:fastly\.)?picsum\.photos/[^\s\"'()<>]*", re.I)
_PICSUM_SEED_RE = re.compile(
    # 与 html_guard 的图床白名单同域：picsum 官方地址与它的 fastly 节点都认。
    r"https://(?:fastly\.)?picsum\.photos/seed/[a-z0-9][a-z0-9-]*/\d{1,4}/\d{1,4}"
    r"(?:\?(?:grayscale|blur=(?:[1-9]|10))(?:&(?:grayscale|blur=(?:[1-9]|10)))*)?"
)
_PAGE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")


def _reject(code: str, message: str) -> NoReturn:
    raise HtmlValidationError(code, message)


@lru_cache(maxsize=1)
def _lucide_icons() -> frozenset[str]:
    """本地离线 Lucide 包导出的图标名（PascalCase）；包缺失时返回空集跳过校验。"""
    try:
        text = LUCIDE_VENDOR_PATH.read_text(encoding="utf-8")
    except OSError:
        return frozenset()
    return frozenset(re.findall(r"\.([A-Z][A-Za-z0-9]*)=[A-Za-z_$][A-Za-z0-9_$]*,", text))


def _to_pascal(name: str) -> str:
    """与 Lucide 运行期一致：shopping-bag → ShoppingBag。"""
    return "".join(p[:1].upper() + p[1:].lower() for p in re.split(r"[^A-Za-z0-9]+", name) if p)


def _check_wording(text: str, location: str) -> None:
    for match in _EMOJI_RE.finditer(text):
        char = match.group(0)
        if char not in _TEXT_SYMBOLS:
            _reject(
                "HTML_EMOJI_FORBIDDEN",
                f'{location}里出现了 Emoji「{char}」；图标一律改用 <i data-lucide="图标名"></i>',
            )
    hit = guard_rules.find_word(text, "wordlists.fakeData")
    if hit:
        _reject(
            "HTML_FAKE_DATA",
            f"{location}里出现了万金油假数据「{hit}」；必须换成贴合当前项目行业的真实业务内容",
        )


def _check_lucide(text: str, location: str) -> None:
    icons = _lucide_icons()
    if not icons:
        return
    for raw in _LUCIDE_ATTR_RE.findall(text):
        if _to_pascal(raw.strip()) not in icons:
            _reject(
                "HTML_LUCIDE_ICON_UNKNOWN",
                f'{location}里的 data-lucide="{raw}" 不是真实存在的 Lucide 图标名，严禁编造；'
                "请到 ui-media/v1/references/lucide-icons.md 选一个已验证的图标名",
            )


def _check_nav(text: str, location: str, allowed_page_ids: set[str] | None = None) -> None:
    if _FAKE_TOAST_NAV_RE.search(text):
        _reject(
            "HTML_FAKE_NAV_TOAST",
            f"{location}存在用 toast 提示假装跨页跳转的写法；"
            "请改用 data-nav=\"目标页面ID\" 或 protoNav('目标页面ID') 做真实跳转",
        )
    for raw in [*_NAV_ATTR_RE.findall(text), *_NAV_CALL_RE.findall(text)]:
        target = raw.strip()
        if not _PAGE_ID_RE.fullmatch(target):
            _reject(
                "HTML_NAV_TARGET_INVALID",
                f"{location}里的跳转目标「{raw}」不是页面编号；跨页跳转只能写 "
                "data-nav=\"页面ID\" 或 protoNav('页面ID')，不能写 #、链接或空值",
            )
        if allowed_page_ids and target not in allowed_page_ids:
            preview = "、".join(sorted(allowed_page_ids)[:12])
            _reject(
                "HTML_NAV_TARGET_UNKNOWN",
                f"{location}里的跳转目标「{target}」不在本项目已规划页面清单内（可选：{preview}）",
            )


def _check_picsum(text: str, location: str) -> None:
    for url in _PICSUM_URL_RE.findall(text):
        if not _PICSUM_SEED_RE.fullmatch(url):
            _reject(
                "HTML_PICSUM_SEED_REQUIRED",
                f"{location}里的占位图「{url}」不符合规范；必须写成 "
                "https://picsum.photos/seed/{小写英文短横线}/{宽}/{高}，保证每次打开图片一致",
            )


def check_page(
    html_text: str,
    components_js: str = "",
    *,
    page_id: str = "",
    allowed_page_ids: Iterable[str] | None = None,
) -> None:
    """写页前的内容硬规则；违反任意一条就整页打回，让模型重写。"""
    location = f"页面 {page_id}" if page_id else "页面"
    allowed_set = (
        {str(item).strip() for item in allowed_page_ids if str(item).strip()}
        if allowed_page_ids is not None
        else None
    )
    for text, where in ((html_text, location), (components_js, "共享组件脚本")):
        if not text:
            continue
        _check_wording(text, where)
        _check_lucide(text, where)
        _check_nav(text, where, allowed_page_ids=allowed_set)
        _check_picsum(text, where)
