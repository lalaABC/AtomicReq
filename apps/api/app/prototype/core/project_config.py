"""项目配置的唯一读取实现。

原先有四处各自实现同一件事：解析 config.js、按 module 分组导航、推导文件名、
校验落盘路径。它们的细节不一致，导致同一个项目在不同界面表现不同。
这里统一收口，所有调用方只依赖本模块。

对外只暴露三件事：
- parse_config_js / read_routes  读 config.js
- build_nav_groups               生成导航分组
- page_slug                      页面文件名

路径校验在 core.workspace（越界校验的根是本项目目录）。
"""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

CONFIG_NAME = "config.js"

# ---------------------------------------------------------------- config.js 解析

_JS_KEY_RE = re.compile(r"([{,]\s*)([A-Za-z_$][\w$]*)(\s*:)")
_JS_SINGLE_QUOTE_RE = re.compile(r"'([^'\\]*(?:\\.[^'\\]*)*)'")
_JS_TRAILING_COMMA_RE = re.compile(r",(\s*[}\]])")
_JS_LINE_COMMENT_RE = re.compile(r"//[^\n]*")
_JS_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_JS_CONFIG_RE = re.compile(r"window\.prototypeConfig\s*=\s*(\{.*\})\s*;?\s*$", re.DOTALL)


def js_object_to_json(source: str) -> str:
    """把 config.js 里的 JS 对象字面量转换为 JSON。

    只覆盖配置文件常见写法：单引号字符串、无引号键、尾逗号、注释。
    这不是通用 JS 解析器；解析失败由调用方回退。
    """
    source = _JS_BLOCK_COMMENT_RE.sub("", source)
    source = _JS_LINE_COMMENT_RE.sub("", source)
    source = _JS_SINGLE_QUOTE_RE.sub(lambda m: json.dumps(m.group(1)), source)
    source = _JS_KEY_RE.sub(lambda m: f'{m.group(1)}"{m.group(2)}"{m.group(3)}', source)
    source = _JS_TRAILING_COMMA_RE.sub(r"\1", source)
    return source


def parse_config_js(config_path: Path) -> dict:
    """解析项目 config.js，返回配置字典；不存在或不合法时返回空字典。"""
    config_path = Path(config_path)
    if not config_path.exists():
        return {}
    text = config_path.read_text(encoding="utf-8")
    match = _JS_CONFIG_RE.search(text)
    if not match:
        return {}
    raw = match.group(1)
    # 先按标准 JSON 试，失败再走 JS 字面量转换
    for candidate in (raw, js_object_to_json(raw)):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return {}


def read_routes(config_path: Path) -> list[dict]:
    """读取 config.js 里的 routes。

    必须复用 parse_config_js：早期版本用朴素的括号切片，遇到单引号或尾逗号
    会静默返回空列表，再写入时就把已有路由丢掉了。
    """
    routes = parse_config_js(config_path).get("routes")
    return [r for r in routes if isinstance(r, dict)] if isinstance(routes, list) else []


# ---------------------------------------------------------------- 页面归一化


def iter_pages(config: dict) -> Iterator[tuple[str, str | None, dict]]:
    """遍历配置里的所有页面，产出 (模块标题, 模块终端, 页面)。"""
    for module in config.get("modules") or []:
        if not isinstance(module, dict):
            continue
        module_title = module.get("title") or module.get("name") or module.get("id") or ""
        module_type = module.get("type") or module.get("channel")
        for page in module.get("pages") or []:
            if isinstance(page, dict):
                yield str(module_title), module_type, page
    for page in config.get("routes") or []:
        if isinstance(page, dict):
            yield "", page.get("channel") or page.get("type"), page


def page_channel(module_type: str | None, page: dict) -> str:
    """判定页面属于 admin / mobile / screen。"""
    channel = str(page.get("type") or page.get("channel") or module_type or "").strip().lower()
    if channel in {"screen", "bigscreen"}:
        return "screen"
    if channel in {"mobile", "miniapp", "app"}:
        return "mobile"
    if channel in {"admin", "web", "pc"}:
        return "admin"
    prefix = str(page.get("id") or "")[:1].upper()
    if prefix == "C":
        return "screen"
    if prefix == "M":
        return "mobile"
    path = str(page.get("path") or page.get("filename") or "")
    if "/screen/" in path:
        return "screen"
    return "admin" if "/admin/" in path else "mobile"


def page_filename(page: dict) -> str:
    """把页面配置里的路径规范为 pages/ 之后的相对路径。"""
    raw = str(page.get("path") or page.get("filename") or page.get("file") or "")
    filename = raw.replace("./", "").lstrip("/")
    if filename.startswith("pages/"):
        filename = filename[len("pages/") :]
    return filename


def is_nav_hidden(page: dict) -> bool:
    """页面是否不进导航。由页面自身声明，外壳不内置业务判断。"""
    return page.get("nav") is False or page.get("navHidden") is True or page.get("hidden") is True


def count_pages(config: dict) -> int:
    """统计配置里的页面总数，兼容 routes 与旧版 modules 两种写法。"""
    return sum(1 for _t, _mt, _p in iter_pages(config))


def page_slug(page: dict) -> str:
    """页面对应的文件名（不含扩展名）。优先用 route，其次用小写 id。"""
    route = str(page.get("route") or "").strip()
    slug = route.strip("/").replace("/", "-").replace(":", "").replace(".", "")
    return slug or str(page.get("id") or "page").lower()


# ---------------------------------------------------------------- 导航分组


def _normalize_group(raw: dict, index: int) -> dict:
    items = []
    for page in raw.get("items") or raw.get("pages") or []:
        if not isinstance(page, dict) or is_nav_hidden(page):
            continue
        items.append(
            {
                "id": page.get("id", ""),
                "title": page.get("title") or page.get("id", ""),
                "file": page_filename(page),
                "icon": page.get("icon") or "fa-solid fa-file-lines",
            }
        )
    title = raw.get("title") or raw.get("name") or raw.get("id") or f"分组{index}"
    return {
        "id": raw.get("id") or title,
        "title": title,
        "icon": raw.get("icon") or "fa-solid fa-folder",
        "items": items,
    }


def groups_from_config(config: dict, channel: str | None = None) -> list[dict]:
    """读取项目自定义的导航分组（nav / navGroups）。

    支持 pageIds 反查写法与 items 直写写法。
    """
    raw_groups = config.get("nav") or config.get("navGroups")
    if not isinstance(raw_groups, list) or not raw_groups:
        return []

    pages = {p.get("id"): p for _t, _mt, p in iter_pages(config) if p.get("id")}

    groups = []
    for idx, raw in enumerate(raw_groups, 1):
        if not isinstance(raw, dict):
            continue
        raw_channel = str(raw.get("channel") or "").strip()
        if channel and raw_channel and raw_channel != channel:
            continue
        if raw.get("items") or raw.get("pages"):
            group = _normalize_group(raw, idx)
        else:
            expanded = {"title": raw.get("title"), "id": raw.get("id"), "icon": raw.get("icon")}
            items = []
            for pid in raw.get("pageIds") or []:
                page = pages.get(pid)
                if not page or is_nav_hidden(page):
                    continue
                items.append(
                    {
                        "id": pid,
                        "title": page.get("title") or pid,
                        "file": page_filename(page),
                        "icon": page.get("icon") or "fa-solid fa-file-lines",
                    }
                )
            expanded["items"] = items
            group = _normalize_group(expanded, idx)
        # 单页分组收成一级菜单，避免“模块名 = 唯一页面”的重复层级
        if len(group["items"]) == 1:
            group = {
                **group,
                "title": group["items"][0]["title"],
                "icon": group["items"][0].get("icon") or group["icon"],
            }
        if group["items"]:
            groups.append(group)
    return groups


def groups_from_modules(config: dict) -> list[dict]:
    """兜底：按页面自带的 module 字段分组，顺序取首次出现顺序。"""
    grouped: OrderedDict[str, list[dict]] = OrderedDict()
    meta: dict[str, dict] = {}
    hidden_modules = {str(m).strip() for m in (config.get("navHiddenModules") or [])}
    for module_title, module_type, page in iter_pages(config):
        if page_channel(module_type, page) != "admin":
            continue
        if is_nav_hidden(page):
            continue
        module = str(page.get("module") or module_title or "").strip()
        if not module or module in hidden_modules:
            continue
        grouped.setdefault(module, []).append(
            {
                "id": page.get("id", ""),
                "title": page.get("title") or page.get("id", ""),
                "file": page_filename(page),
                "icon": page.get("icon") or "fa-solid fa-file-lines",
            }
        )
        if module not in meta:
            meta[module] = {
                "title": page.get("moduleTitle") or module,
                "icon": page.get("moduleIcon") or "fa-solid fa-folder",
            }

    groups = []
    for name, items in grouped.items():
        info = meta.get(name, {})
        if len(items) == 1:
            only = items[0]
            groups.append(
                {
                    "id": name,
                    "title": only["title"],
                    "icon": info.get("icon", "fa-solid fa-folder"),
                    "items": [only],
                }
            )
        else:
            groups.append(
                {
                    "id": name,
                    "title": info.get("title", name),
                    "icon": info.get("icon", "fa-solid fa-folder"),
                    "items": items,
                }
            )
    return groups


def build_nav_groups(config: dict, channel: str = "admin") -> list[dict]:
    """生成外壳导航：项目自定义分组优先，否则按 module 通用推导。"""
    return groups_from_config(config, channel) or groups_from_modules(config)


def nav_groups_from_pages(pages: list[dict], routes: list[dict]) -> list[dict]:
    """从“页面规格 + 路由”生成导航声明，供生成器写入 config.js。

    只使用项目自身数据（module、图标），不含任何业务模块名单。
    """
    by_id = {r["id"]: r for r in routes if r.get("id")}
    grouped: OrderedDict[tuple, dict] = OrderedDict()
    for page in pages:
        pid = page.get("id")
        route = by_id.get(pid)
        module = str(page.get("module") or "").strip()
        if not route or not module or is_nav_hidden(page):
            continue
        key = (route.get("channel", ""), module)
        group = grouped.setdefault(
            key,
            {
                "id": module,
                "title": page.get("moduleTitle") or module,
                "icon": page.get("moduleIcon") or "fa-solid fa-folder",
                "channel": route.get("channel", ""),
                "pageIds": [],
            },
        )
        group["pageIds"].append(pid)
    return list(grouped.values())


def write_config_js(
    target_dir: Path,
    project_name: str,
    version: str,
    routes: list[dict],
    nav_groups: list[dict] | None = None,
) -> Path:
    """把 routes / nav 写成 config.js，返回路径。"""
    config: dict[str, Any] = {
        "project": {"name": project_name, "version": version},
        "routes": routes,
    }
    if nav_groups:
        config["nav"] = nav_groups
    path = Path(target_dir) / CONFIG_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "window.prototypeConfig = " + json.dumps(config, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )
    return path


def nav_groups_from_routes(routes: list[dict]) -> list[dict]:
    """仅根据 routes 构建导航分组（用于并发写页完成后统一生成 config.js）。"""
    pages_like = [
        {
            "id": r.get("id"),
            "module": r.get("module") or "",
            "moduleTitle": r.get("moduleTitle") or r.get("module") or "",
            "moduleIcon": r.get("moduleIcon") or "fa-solid fa-folder",
            "navHidden": is_nav_hidden(r),
        }
        for r in routes
        if isinstance(r, dict) and r.get("id")
    ]
    return nav_groups_from_pages(pages_like, routes)
