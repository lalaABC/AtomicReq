"""原型页面与主题落盘的桥接动作（主题、写页、汇总配置、读页与修订）。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.prototype import html_guard
from app.prototype.agent_bridge_components import read_components_js
from app.prototype.agent_bridge_page_edits import (
    CHANNEL_DIR,
    _channel_for_page,
    _collect_allowed_page_ids,
    _read_theme_css,
    _require_approved,
    action_read_page,
    action_revise_page,
    action_revise_region,
    read_theme_meta,
)
from app.prototype.bridge_context import BridgeError, page_target, require_context
from app.prototype.core import endpoints as endpoint_core
from app.prototype.core import project_config

__all__ = [
    "CHANNEL_DIR",
    "action_finalize_config",
    "action_read_page",
    "action_revise_page",
    "action_revise_region",
    "action_write_page",
    "action_write_theme",
    "read_theme_meta",
]


def _validate_single_page_scope(payload: dict, page_id: str) -> None:
    locked = {str(x).strip() for x in (payload.get("lockedPages") or []) if str(x).strip()}
    if page_id in locked:
        raise BridgeError(f"页面 {page_id} 已启用人工精修锁，禁止覆盖写入")
    approved_pages = [
        str(x).strip() for x in (payload.get("approvedPages") or []) if str(x).strip()
    ]
    if approved_pages and page_id not in set(approved_pages):
        raise BridgeError(
            f"页面 {page_id} 不在已确认页面清单内（允许：{', '.join(approved_pages[:10])}）"
        )
    approved_endpoints = [
        str(x).strip() for x in (payload.get("approvedEndpoints") or []) if str(x).strip()
    ]
    if approved_endpoints:
        offenders = endpoint_core.pages_outside_endpoints([{"id": page_id}], approved_endpoints)
        if offenders:
            raise BridgeError(
                f"页面 {page_id} 不属于已确认业务端（已确认：{', '.join(approved_endpoints)}）"
            )


def action_write_theme(payload: dict) -> dict:
    """校验并落盘项目共享主题 CSS（pages/theme.css）与元信息（theme.json）。"""
    _require_approved(payload, "write_theme")
    ctx = require_context()
    output = ctx.output
    try:
        clean_css = html_guard.validate_theme_css(str(payload.get("css") or ""))
    except html_guard.HtmlValidationError as exc:
        raise BridgeError(f"{exc.code}: {exc.message}") from exc

    theme_path = output / html_guard.THEME_CSS_REL
    theme_path.parent.mkdir(parents=True, exist_ok=True)
    theme_path.write_text(clean_css + "\n", encoding="utf-8")

    meta = {
        "themeName": str(payload.get("themeName") or "默认主题").strip(),
        "industry": str(payload.get("industry") or "").strip(),
        "tokens": payload.get("tokens") if isinstance(payload.get("tokens"), dict) else {},
        "notes": str(payload.get("notes") or "").strip(),
    }
    (output / html_guard.THEME_META_NAME).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    config_path = output / project_config.CONFIG_NAME
    if not config_path.exists():
        project_config.write_config_js(
            output,
            str(payload.get("projectName") or payload.get("name") or "未命名原型"),
            str(payload.get("version") or "v1.0"),
            [],
        )
    return {
        "ok": True,
        "data": {
            "themeFile": str(theme_path),
            "bytes": len(clean_css.encode("utf-8")),
            "themeName": meta["themeName"],
        },
    }


def _upsert_single_route(
    output: Path, *, route: dict[str, Any], project_name: str, version: str
) -> None:
    config_path = output / project_config.CONFIG_NAME
    existing = project_config.parse_config_js(config_path)
    routes = [r for r in (existing.get("routes") or []) if isinstance(r, dict)]
    pid = str(route["id"])
    updated = False
    for idx, item in enumerate(routes):
        if str(item.get("id")) == pid:
            routes[idx] = {**item, **route}
            updated = True
            break
    if not updated:
        routes.append(route)
    project = existing.get("project") or {}
    final_name = project_name or project.get("name") or "未命名原型"
    final_ver = project.get("version") or version
    project_config.write_config_js(
        output, final_name, final_ver, routes, project_config.nav_groups_from_routes(routes)
    )


def action_write_page(payload: dict) -> dict:
    """校验单页 HTML 安全与契约后落盘；支持 `updateConfig=False` 供并发后统一写 config.js。"""
    _require_approved(payload, "write_page")
    page_id = str(payload.get("id") or payload.get("pageId") or "").strip()
    if not page_id:
        raise BridgeError("write_page 需要页面 id")
    _validate_single_page_scope(payload, page_id)

    title = str(payload.get("title") or payload.get("name") or page_id).strip()
    module = str(payload.get("module") or "核心模块").strip()
    channel = _channel_for_page(page_id, str(payload.get("channel") or ""))
    nav_hidden = payload.get("navHidden") is True
    ctx = require_context()
    output = ctx.output
    try:
        processed = html_guard.process_page_html(
            str(payload.get("html") or ""),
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

    subdir = CHANNEL_DIR.get(channel, "admin")
    filename = f"{project_config.page_slug({'id': page_id, 'route': payload.get('route')})}.html"
    target = page_target(ctx, f"{subdir}/{filename}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(processed["html"], encoding="utf-8")

    route: dict[str, Any] = {
        "id": page_id,
        "title": title,
        "path": f"./pages/{subdir}/{filename}",
        "channel": channel,
        "module": module,
    }
    if payload.get("icon"):
        route["icon"] = str(payload["icon"]).strip()
    if payload.get("moduleIcon"):
        route["moduleIcon"] = str(payload["moduleIcon"]).strip()
    if payload.get("tabLabel"):
        route["tabLabel"] = str(payload["tabLabel"]).strip()[:6]
    if isinstance(payload.get("tabOrder"), int | float):
        route["tabOrder"] = int(payload["tabOrder"])
    if nav_hidden:
        route["navHidden"] = True

    if payload.get("updateConfig", True):
        _upsert_single_route(
            output,
            route=route,
            project_name=str(payload.get("projectName") or payload.get("name") or ""),
            version=str(payload.get("version") or "v1.0"),
        )
    data: dict[str, Any] = {
        "id": page_id,
        "title": title,
        "channel": channel,
        "module": module,
        "route": route,
        "file": target.relative_to(output).as_posix(),
        "htmlBytes": processed["bytes"],
        "regions": processed["regions"],
        "viewer": ctx.viewer,
    }
    if processed.get("warnings"):
        data["warnings"] = processed["warnings"]
    return {"ok": True, "data": data}


def _merge_ordered_routes(
    prev_routes: list[dict[str, Any]],
    incoming: list[dict[str, Any]],
    page_order: list[str],
) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {str(r["id"]): r for r in prev_routes if r.get("id")}
    for route in incoming:
        pid = str(route["id"])
        by_id[pid] = {**by_id.get(pid, {}), **route}
    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for pid in [*page_order, *[str(r.get("id") or "") for r in prev_routes + incoming]]:
        if pid and pid in by_id and pid not in seen:
            ordered.append(by_id[pid])
            seen.add(pid)
    return ordered


def _is_placeholder_or_missing(ctx: Any, route: dict[str, Any]) -> bool:
    rel = project_config.page_filename(route)
    if not rel:
        return True
    target = page_target(ctx, rel)
    if not target.is_file():
        return True
    try:
        return 'data-proto-skeleton="1"' in target.read_text(encoding="utf-8")
    except OSError:
        return False


def action_finalize_config(payload: dict) -> dict:
    """并发写页结束后，按指定顺序把合并后的 routes 一次性写入 config.js。"""
    _require_approved(payload, "finalize_config")
    ctx = require_context()
    output = ctx.output
    incoming = [r for r in (payload.get("routes") or []) if isinstance(r, dict) and r.get("id")]
    if not incoming:
        raise BridgeError("finalize_config 需要非空的 routes 数组")
    config_path = output / project_config.CONFIG_NAME
    existing = project_config.parse_config_js(config_path)
    prev_routes = [r for r in (existing.get("routes") or []) if isinstance(r, dict)]
    drop_ids = {str(x).strip() for x in (payload.get("dropPages") or []) if str(x).strip()}
    if drop_ids:
        incoming_ids = {str(r["id"]) for r in incoming}
        prev_routes = [
            r
            for r in prev_routes
            if str(r.get("id") or "") not in (drop_ids - incoming_ids)
            or not _is_placeholder_or_missing(ctx, r)
        ]
    order = [str(x) for x in (payload.get("pageOrder") or []) if str(x)]
    ordered = _merge_ordered_routes(prev_routes, incoming, order)
    project = existing.get("project") or {}
    name = str(payload.get("name") or project.get("name") or "未命名原型")
    version = str(payload.get("version") or project.get("version") or "v1.0")
    project_config.write_config_js(
        output, name, version, ordered, project_config.nav_groups_from_routes(ordered)
    )
    return {
        "ok": True,
        "data": {
            "routes": len(ordered),
            "config": config_path.name,
            "viewer": ctx.viewer,
        },
    }
