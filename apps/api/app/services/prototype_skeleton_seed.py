"""原型生成期骨架屏 HTML 模板与 staging 预占位落盘。"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from app.prototype.core import project_config


def _infer_channel_by_prefix(page_id: str) -> str:
    prefix = str(page_id or "").strip()[:1].upper()
    if prefix == "M":
        return "mobile"
    if prefix == "C":
        return "screen"
    if prefix == "T":
        return "kiosk"
    return "admin"


def _mobile_skeleton_markup() -> str:
    icon_cell = (
        '<div class="sk-icon-item">'
        '<div class="sk-icon-box sk-shimmer"></div>'
        '<div class="sk-line sk-shimmer sk-w-60"></div>'
        "</div>"
    )
    icons = "\n        ".join([icon_cell] * 8)
    list_rows = "\n        ".join(
        f'<div class="sk-list-card">'
        f'<div class="sk-thumb sk-shimmer"></div>'
        f'<div class="sk-list-lines">'
        f'<div class="sk-line sk-shimmer {w1}"></div>'
        f'<div class="sk-line sk-shimmer {w2}"></div>'
        f"</div></div>"
        for w1, w2 in [("sk-w-70", "sk-w-45"), ("sk-w-80", "sk-w-50"), ("sk-w-65", "sk-w-40")]
    )
    return (
        f'\n    <div class="sk-mobile-wrap">'
        f'\n      <div class="sk-banner sk-shimmer"></div>'
        f'\n      <div class="sk-icon-grid">\n        {icons}\n      </div>'
        f'\n      <div class="sk-list-stack">\n        {list_rows}\n      </div>'
        f"\n    </div>"
    )


def _screen_skeleton_markup() -> str:
    kpis = "\n      ".join(
        f'<div class="sk-panel">'
        f'<div class="sk-line sk-shimmer {w1}"></div>'
        f'<div class="sk-line sk-line-lg sk-shimmer {w2}"></div>'
        f"</div>"
        for w1, w2 in [
            ("sk-w-45", "sk-w-65"),
            ("sk-w-50", "sk-w-60"),
            ("sk-w-40", "sk-w-70"),
            ("sk-w-55", "sk-w-60"),
        ]
    )
    chart_card = (
        '<div class="sk-panel sk-panel-tall">'
        '<div class="sk-line sk-shimmer sk-w-45"></div>'
        '<div class="sk-chart-block sk-shimmer"></div>'
        "</div>"
    )
    return (
        f'\n    <div class="sk-screen-kpi-row">\n      {kpis}\n    </div>'
        f'\n    <div class="sk-screen-grid">'
        f'\n      <div class="sk-screen-col">{chart_card}{chart_card}</div>'
        f'\n      <div class="sk-screen-col">'
        f'<div class="sk-panel sk-panel-center">'
        f'<div class="sk-line sk-shimmer sk-w-35"></div>'
        f'<div class="sk-chart-hero sk-shimmer"></div>'
        f"</div></div>"
        f'\n      <div class="sk-screen-col">{chart_card}{chart_card}</div>'
        f"\n    </div>"
    )


def _admin_skeleton_markup() -> str:
    kpis = "\n      ".join(
        f'<div class="sk-card">'
        f'<div class="sk-line sk-shimmer {w1}"></div>'
        f'<div class="sk-line sk-line-lg sk-shimmer {w2}"></div>'
        f"</div>"
        for w1, w2 in [
            ("sk-w-45", "sk-w-60"),
            ("sk-w-50", "sk-w-55"),
            ("sk-w-40", "sk-w-65"),
            ("sk-w-55", "sk-w-50"),
        ]
    )
    rows = "\n      ".join(
        f'<div class="sk-table-row{cls}">'
        f'<div class="sk-line sk-shimmer sk-w-15"></div>'
        f'<div class="sk-line sk-shimmer {w2}"></div>'
        f'<div class="sk-line sk-shimmer {w3}"></div>'
        f'<div class="sk-line sk-shimmer {w4}"></div>'
        f"</div>"
        for cls, w2, w3, w4 in [
            (" sk-table-head", "sk-w-25", "sk-w-20", "sk-w-20"),
            ("", "sk-w-30", "sk-w-20", "sk-w-15"),
            ("", "sk-w-25", "sk-w-25", "sk-w-15"),
            ("", "sk-w-35", "sk-w-15", "sk-w-15"),
            ("", "sk-w-25", "sk-w-20", "sk-w-20"),
            ("", "sk-w-30", "sk-w-20", "sk-w-15"),
        ]
    )
    return (
        f'\n    <div class="sk-kpi-grid">\n      {kpis}\n    </div>'
        f'\n    <div class="sk-card sk-filter-bar">'
        f'<div class="sk-pill sk-shimmer"></div>'
        f'<div class="sk-pill sk-shimmer"></div>'
        f'<div class="sk-pill sk-shimmer"></div>'
        f'<div class="sk-btn-pill sk-shimmer"></div>'
        f"</div>"
        f'\n    <div class="sk-card sk-table-card">\n      {rows}\n    </div>'
    )


def _skeleton_body_markup(channel: str) -> str:
    if channel == "mobile":
        return _mobile_skeleton_markup()
    if channel == "screen":
        return _screen_skeleton_markup()
    return _admin_skeleton_markup()


_SKELETON_CSS = """
  * { box-sizing: border-box; }
  body {
    margin: 0;
    min-height: 100vh;
    font-family: system-ui, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
  }
  body.sk-theme-light {
    background: #f8fafc; color: #0f172a;
    --sk-card-bg: #ffffff; --sk-card-border: #e2e8f0;
    --sk-shimmer-a: #f1f5f9; --sk-shimmer-b: #e2e8f0;
    --sk-badge-bg: #eff6ff; --sk-badge-fg: #1d4ed8; --sk-muted: #64748b;
  }
  body.sk-theme-screen {
    background: #070d1a; color: #e2e8f0;
    --sk-card-bg: #0f172a; --sk-card-border: #1e293b;
    --sk-shimmer-a: #1e293b; --sk-shimmer-b: #334155;
    --sk-badge-bg: rgba(14, 165, 233, 0.16); --sk-badge-fg: #38bdf8; --sk-muted: #94a3b8;
  }
  .skeleton-shell { padding: 20px 24px 32px; max-width: 1440px; margin: 0 auto; }
  .sk-topbar {
    display: flex; align-items: center; justify-content: space-between; gap: 16px;
    padding: 16px 20px; background: var(--sk-card-bg);
    border: 1px solid var(--sk-card-border); border-radius: 12px; margin-bottom: 16px;
  }
  .sk-title-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .sk-title { margin: 0; font-size: 16px; font-weight: 600; }
  .sk-module-tag {
    font-size: 12px; padding: 2px 8px; border-radius: 999px;
    border: 1px solid var(--sk-card-border); color: var(--sk-muted);
  }
  .sk-status-pill {
    display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 500;
    padding: 4px 10px; border-radius: 999px; background: var(--sk-badge-bg);
    color: var(--sk-badge-fg); white-space: nowrap;
  }
  .sk-dot {
    width: 6px; height: 6px; border-radius: 50%; background: currentColor;
    animation: proto-pulse 1.2s ease-in-out infinite;
  }
  .sk-desc { margin: 6px 0 0; font-size: 12px; color: var(--sk-muted); }
  .sk-shimmer {
    background: linear-gradient(90deg, var(--sk-shimmer-a) 25%, var(--sk-shimmer-b) 50%,
      var(--sk-shimmer-a) 75%);
    background-size: 200% 100%; animation: proto-shimmer 1.6s ease-in-out infinite;
    border-radius: 6px;
  }
  @keyframes proto-shimmer {
    0% { background-position: 200% 0; }
    100% { background-position: -200% 0; }
  }
  @keyframes proto-pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
  .sk-kpi-grid {
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin-bottom: 16px;
  }
  .sk-card, .sk-panel {
    background: var(--sk-card-bg); border: 1px solid var(--sk-card-border);
    border-radius: 12px; padding: 16px;
  }
  .sk-line { height: 12px; margin-bottom: 10px; }
  .sk-line:last-child { margin-bottom: 0; }
  .sk-line-lg { height: 24px; }
  .sk-w-15 { width: 15%; } .sk-w-20 { width: 20%; } .sk-w-25 { width: 25%; }
  .sk-w-30 { width: 30%; } .sk-w-35 { width: 35%; } .sk-w-40 { width: 40%; }
  .sk-w-45 { width: 45%; } .sk-w-50 { width: 50%; } .sk-w-55 { width: 55%; }
  .sk-w-60 { width: 60%; } .sk-w-65 { width: 65%; } .sk-w-70 { width: 70%; }
  .sk-w-80 { width: 80%; }
  .sk-filter-bar { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
  .sk-pill { height: 32px; width: 150px; }
  .sk-btn-pill { height: 32px; width: 88px; margin-left: auto; }
  .sk-table-card { padding: 8px 16px; }
  .sk-table-row {
    display: flex; align-items: center; justify-content: space-between; gap: 16px;
    padding: 14px 0; border-bottom: 1px solid var(--sk-card-border);
  }
  .sk-table-row:last-child { border-bottom: 0; }
  .sk-table-row .sk-line { margin-bottom: 0; }
  .sk-mobile-wrap { max-width: 440px; margin: 0 auto; }
  .sk-banner { height: 128px; border-radius: 14px; margin-bottom: 16px; }
  .sk-icon-grid {
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px;
    margin-bottom: 16px; padding: 14px; background: var(--sk-card-bg);
    border: 1px solid var(--sk-card-border); border-radius: 12px;
  }
  .sk-icon-item { display: flex; flex-direction: column; align-items: center; gap: 8px; }
  .sk-icon-box { width: 40px; height: 40px; border-radius: 12px; }
  .sk-list-stack { display: flex; flex-direction: column; gap: 12px; }
  .sk-list-card {
    display: flex; align-items: center; gap: 12px; padding: 14px;
    background: var(--sk-card-bg); border: 1px solid var(--sk-card-border); border-radius: 12px;
  }
  .sk-thumb { width: 52px; height: 52px; border-radius: 10px; flex-shrink: 0; }
  .sk-list-lines { flex: 1; }
  .sk-screen-kpi-row {
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin-bottom: 16px;
  }
  .sk-screen-grid { display: grid; grid-template-columns: 1fr 1.5fr 1fr; gap: 14px; }
  .sk-screen-col { display: flex; flex-direction: column; gap: 14px; }
  .sk-chart-block { height: 160px; margin-top: 8px; border-radius: 8px; }
  .sk-chart-hero { height: 374px; margin-top: 8px; border-radius: 10px; }
  @media (max-width: 520px) {
    .skeleton-shell { padding: 14px 14px 24px; }
    .sk-topbar { flex-direction: column; align-items: flex-start; gap: 10px; padding: 14px; }
  }
"""


def render_skeleton_page_html(
    page_id: str, title: str, _module: str, channel: str, _description: str = ""
) -> str:
    """生成纯离线、无顶部噪点且带柔和 shimmer 动效的骨架屏占位 HTML。"""
    ch = str(channel or "admin").strip().lower()
    safe_id = html.escape(str(page_id or "").strip(), quote=True)
    safe_title = html.escape(str(title or page_id).strip(), quote=True)
    body_markup = _skeleton_body_markup(ch)
    theme_class = "sk-theme-screen" if ch == "screen" else "sk-theme-light"

    return (
        "<!DOCTYPE html>\n"
        '<html lang="zh-CN">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f"<title>{safe_title}</title>\n"
        f"<style>{_SKELETON_CSS}</style>\n"
        '<script src="/static/shell-bridge.js"></script>\n</head>\n'
        f'<body class="{theme_class}" data-page-id="{safe_id}" data-proto-skeleton="1">\n'
        '  <main class="skeleton-shell" data-region="skeleton-placeholder">\n'
        f"    {body_markup}\n"
        "  </main>\n"
        '  <script src="/static/annotate.js"></script>\n'
        "</body>\n</html>\n"
    )


def _read_existing_staging_config(stage_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    config = project_config.parse_config_js(stage_dir / project_config.CONFIG_NAME)
    raw_routes = config.get("routes")
    if isinstance(raw_routes, list) and raw_routes:
        return config, [dict(r) for r in raw_routes if isinstance(r, dict) and r.get("id")]
    fallback_routes: list[dict[str, Any]] = []
    for mod_title, mod_type, page in project_config.iter_pages(config):
        pid = str(page.get("id") or "").strip()
        if not pid:
            continue
        ch = project_config.page_channel(mod_type, page)
        rel = project_config.page_filename(page) or f"{ch}/{pid.lower()}.html"
        entry: dict[str, Any] = {
            "id": pid,
            "title": page.get("title") or page.get("name") or pid,
            "path": f"./pages/{rel}",
            "channel": ch,
            "module": page.get("module") or mod_title or "核心模块",
        }
        if project_config.is_nav_hidden(page):
            entry["navHidden"] = True
        fallback_routes.append(entry)
    return config, fallback_routes


def seed_staging_placeholders(
    stage_dir: Path,
    prototype_name: str,
    approved_pages: list[str],
    plan_pages: list[dict[str, Any]] | None,
    locked_page_ids: set[str],
) -> list[dict[str, Any]]:
    """在 staging 目录预写入骨架屏占位页与合并后的 config.js，绝不覆盖锁页。"""
    from app.services.prototype_generation_staging import ArtifactValidationError

    existing_cfg, existing_routes = _read_existing_staging_config(stage_dir)
    locked_set = {str(x).strip() for x in (locked_page_ids or set()) if str(x).strip()}

    plan_map: dict[str, dict[str, Any]] = {}
    for item in plan_pages or []:
        if isinstance(item, dict):
            pid = str(item.get("id") or "").strip()
            if pid:
                plan_map[pid] = item

    routes_by_id: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for route in existing_routes:
        pid = str(route.get("id") or "").strip()
        if pid and pid not in routes_by_id:
            routes_by_id[pid] = dict(route)
            order.append(pid)

    pages_root = (stage_dir / "pages").resolve()
    pages_root.mkdir(parents=True, exist_ok=True)
    seeded_pages: list[dict[str, Any]] = []

    for raw_pid in approved_pages:
        pid = str(raw_pid or "").strip()
        if not pid or pid in locked_set:
            continue
        meta = plan_map.get(pid) or {}
        prev = routes_by_id.get(pid) or {}
        raw_title = meta.get("title") or meta.get("name") or prev.get("title") or pid
        title = str(raw_title).strip() or pid
        module = str(meta.get("module") or prev.get("module") or pid).strip() or pid
        description = str(meta.get("description") or meta.get("purpose") or "").strip()
        channel = _infer_channel_by_prefix(pid)
        rel_path = f"pages/{channel}/{pid.lower()}.html"
        target = (stage_dir / rel_path).resolve()
        if not target.is_relative_to(pages_root):
            raise ArtifactValidationError("PROTOTYPE_PAGE_PATH_INVALID", f"页面 {pid} 路径越界")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            render_skeleton_page_html(pid, title, module, channel, description),
            encoding="utf-8",
        )
        routes_by_id[pid] = {
            **prev,
            "id": pid,
            "title": title,
            "path": f"./{rel_path}",
            "channel": channel,
            "module": module,
        }
        if pid not in order:
            order.append(pid)
        seeded_pages.append({"id": pid, "title": title, "module": module, "channel": channel})

    merged_routes = [routes_by_id[pid] for pid in order if pid in routes_by_id]
    raw_proj = existing_cfg.get("project")
    proj_meta: dict[str, Any] = raw_proj if isinstance(raw_proj, dict) else {}
    final_name = str(prototype_name or proj_meta.get("name") or "未命名原型")
    final_version = str(proj_meta.get("version") or "v1.0")
    nav_groups = project_config.nav_groups_from_routes(merged_routes)
    project_config.write_config_js(stage_dir, final_name, final_version, merged_routes, nav_groups)
    return seeded_pages
