"""原型页面读取与修订的桥接动作（读页、整页覆写、按区块替换）。

主题读取、分端识别与写入前校验也在本模块，供写页动作复用。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.prototype import components_guard, html_guard
from app.prototype.agent_bridge_components import (
    read_components_js,
    read_components_meta,
)
from app.prototype.bridge_context import BridgeError, page_target, require_context
from app.prototype.core import project_config
from app.prototype.revision_routes import update_revision_route

CHANNEL_DIR = {"admin": "admin", "mobile": "mobile", "screen": "screen"}


def _channel_for_page(page_id: str, raw_channel: str = "") -> str:
    ch = str(raw_channel or "").strip().lower()
    if ch in ("admin", "mobile", "screen"):
        return ch
    prefix = str(page_id or "")[:1].upper()
    if prefix == "M":
        return "mobile"
    if prefix == "C":
        return "screen"
    return "admin"


def _read_theme_css(output: Path) -> str:
    path = output / html_guard.THEME_CSS_REL
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def read_theme_meta(output: Path) -> dict[str, Any]:
    path = output / html_guard.THEME_META_NAME
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def _require_approved(payload: dict, action_name: str) -> None:
    if not payload.get("planApproved"):
        raise BridgeError(
            f"未获确认：{action_name} 需要 planApproved=true。"
            "请先以规划模式产出方案，由用户确认后再执行写入。"
        )


def _collect_allowed_page_ids(output: Path, payload: dict[str, Any]) -> list[str] | None:
    """汇总当前项目可跳转的目标页面编号（knownPages / approvedPages / 已有 config.js）。"""
    collected: list[str] = []
    seen: set[str] = set()
    for key in ("knownPages", "approvedPages"):
        for raw in payload.get(key) or []:
            pid = str(raw).strip()
            if pid and pid not in seen:
                seen.add(pid)
                collected.append(pid)
    config_path = output / project_config.CONFIG_NAME
    if config_path.is_file():
        for route in project_config.parse_config_js(config_path).get("routes") or []:
            if isinstance(route, dict):
                pid = str(route.get("id") or "").strip()
                if pid and pid not in seen:
                    seen.add(pid)
                    collected.append(pid)
    return collected or None


def _find_route(output: Path, page_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    config_path = output / project_config.CONFIG_NAME
    if not config_path.exists():
        raise BridgeError(f"项目不存在或缺少 config.js：{output.name}")
    config = project_config.parse_config_js(config_path)
    for _mod, _mtype, page in project_config.iter_pages(config):
        if str(page.get("id") or "") == page_id:
            return config, page
    raise BridgeError(f"项目中找不到页面：{page_id}")


def action_read_page(payload: dict) -> dict:
    """读取目标页当前 HTML 源码（剥离服务端注入段）与项目主题 CSS。"""
    ctx = require_context()
    output = ctx.output
    page_id = str(payload.get("pageId") or payload.get("id") or "").strip()
    if not page_id:
        raise BridgeError("read_page 需要 pageId")
    config, route = _find_route(output, page_id)
    rel = project_config.page_filename(route)
    target = page_target(ctx, rel)
    if not target.is_file():
        raise BridgeError(f"页面文件不存在：{rel}")
    components_meta = read_components_meta(output)
    return {
        "ok": True,
        "data": {
            "pageId": page_id,
            "route": route,
            "html": html_guard.strip_injected_for_edit(target.read_text(encoding="utf-8")),
            "themeCss": _read_theme_css(output),
            "themeMeta": read_theme_meta(output),
            "componentsMeta": components_meta,
            "componentsGuide": components_guard.format_components_guide(components_meta),
            "project": config.get("project") or {},
        },
    }


def action_revise_page(payload: dict) -> dict:
    """按修改后的完整 HTML 覆写单个已有页面，校验安全规则、锁定区域保护并检测内容是否变化。"""
    _require_approved(payload, "revise_page")
    ctx = require_context()
    output = ctx.output
    page_id = str(payload.get("pageId") or payload.get("id") or "").strip()
    if not page_id:
        raise BridgeError("revise_page 需要 pageId")
    locked = {str(x).strip() for x in (payload.get("lockedPages") or []) if str(x).strip()}
    if page_id in locked:
        raise BridgeError(f"页面 {page_id} 已启用人工精修锁，请先解锁再修改")

    config, route = _find_route(output, page_id)
    title = str(payload.get("title") or route.get("title") or page_id).strip()
    module = str(payload.get("module") or route.get("module") or "核心模块").strip()
    channel = _channel_for_page(page_id, str(payload.get("channel") or route.get("channel") or ""))
    nav_hidden = route.get("navHidden") is True

    rel = project_config.page_filename(route)
    subdir = CHANNEL_DIR.get(channel, "admin")
    filename = Path(rel).name if rel else f"{page_id.lower()}.html"
    pages_root = (output / "pages").resolve()
    target = page_target(ctx, rel or f"{subdir}/{filename}")
    previous = target.read_text(encoding="utf-8") if target.is_file() else None

    target_region = str(payload.get("targetRegion") or "").strip()
    raw_html = str(payload.get("html") or "")
    if target_region and previous is not None:
        prev_clean = html_guard.strip_injected_for_edit(previous)
        mismatches = html_guard.untouched_region_mismatches(prev_clean, raw_html, target_region)
        if mismatches:
            raise BridgeError(
                f"HTML_UNTOUCHED_REGION_MODIFIED: 本次锁定只允许修订区块「{target_region}」，"
                f"禁止改动其他区块：{'、'.join(mismatches)}"
            )

    try:
        processed = html_guard.process_page_html(
            raw_html,
            page_id=page_id,
            title=title,
            theme_css=_read_theme_css(output),
            components_js=read_components_js(output),
            require_region=bool(payload.get("requireRegion", True)),
            allowed_page_ids=_collect_allowed_page_ids(output, payload),
            channel=channel,
            nav_hidden=nav_hidden,
            enforce_layout=bool(payload.get("enforceLayout", False)),
        )
    except html_guard.HtmlValidationError as exc:
        raise BridgeError(f"{exc.code}: {exc.message}") from exc

    target.parent.mkdir(parents=True, exist_ok=True)
    changed = previous != processed["html"]
    target.write_text(processed["html"], encoding="utf-8")

    routes = [r for r in (config.get("routes") or []) if isinstance(r, dict)]
    rel_subdir = target.parent.relative_to(pages_root).as_posix()
    update_revision_route(
        routes, page_id, {"name": title, "module": module}, channel, rel_subdir, target.name
    )
    project = config.get("project") or {}
    project_config.write_config_js(
        output,
        project.get("name") or "未命名原型",
        project.get("version") or "v1.0",
        routes,
        project_config.nav_groups_from_routes(routes),
    )
    data: dict[str, Any] = {
        "pageId": page_id,
        "channel": channel,
        "file": target.relative_to(output).as_posix(),
        "htmlBytes": processed["bytes"],
        "regions": processed["regions"],
        "changed": changed,
        "summary": str(payload.get("summary") or "").strip(),
        "viewer": ctx.viewer,
    }
    if processed.get("warnings"):
        data["warnings"] = processed["warnings"]
    return {"ok": True, "data": data}


def action_revise_region(payload: dict) -> dict:
    """精确替换页面中指定 data-region 区块的 HTML，其余区块物理保持不变。"""
    _require_approved(payload, "revise_region")
    ctx = require_context()
    output = ctx.output
    page_id = str(payload.get("pageId") or payload.get("id") or "").strip()
    region = str(payload.get("region") or "").strip()
    if not page_id or not region:
        raise BridgeError("revise_region 需要 pageId 与 region")
    locked = {str(x).strip() for x in (payload.get("lockedPages") or []) if str(x).strip()}
    if page_id in locked:
        raise BridgeError(f"页面 {page_id} 已启用人工精修锁，请先解锁再修改")

    config, route = _find_route(output, page_id)
    rel = project_config.page_filename(route)
    target = page_target(ctx, rel)
    if not target.is_file():
        raise BridgeError(f"页面文件不存在：{rel}")

    previous = target.read_text(encoding="utf-8")
    prev_clean = html_guard.strip_injected_for_edit(previous)
    title = str(route.get("title") or page_id).strip()
    channel = _channel_for_page(page_id, str(route.get("channel") or ""))
    nav_hidden = route.get("navHidden") is True

    try:
        raw_snippet = str(payload.get("html") or "")
        merged_html = html_guard.replace_region_html(prev_clean, region, raw_snippet)
        processed = html_guard.process_page_html(
            merged_html,
            page_id=page_id,
            title=title,
            theme_css=_read_theme_css(output),
            components_js=read_components_js(output),
            require_region=True,
            allowed_page_ids=_collect_allowed_page_ids(output, payload),
            channel=channel,
            nav_hidden=nav_hidden,
            enforce_layout=bool(payload.get("enforceLayout", False)),
        )
    except html_guard.HtmlValidationError as exc:
        raise BridgeError(f"{exc.code}: {exc.message}") from exc

    changed = previous != processed["html"]
    target.write_text(processed["html"], encoding="utf-8")
    data: dict[str, Any] = {
        "pageId": page_id,
        "region": region,
        "channel": channel,
        "file": target.relative_to(output).as_posix(),
        "htmlBytes": processed["bytes"],
        "regions": processed["regions"],
        "changed": changed,
        "summary": str(payload.get("summary") or "").strip(),
        "viewer": ctx.viewer,
    }
    if processed.get("warnings"):
        data["warnings"] = processed["warnings"]
    return {"ok": True, "data": data}
