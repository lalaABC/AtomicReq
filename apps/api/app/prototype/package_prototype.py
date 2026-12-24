"""把生成好的原型项目打包成可离线分发的 zip。

用法：
    python -m app.prototype.package_prototype \
        --project data/tenants/<租户>/projects/<项目>/prototypes/<原型> --out dist --name 项目原型

产物：
    dist/<slug>/               可直接双击 index.html 打开
    dist/<slug>.zip            分发包
"""

from __future__ import annotations

import argparse
import html
import io
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

from app.prototype import paths
from app.prototype.html_guard import ensure_runtime_scripts

VENDOR_DIR = paths.STATIC_DIR / "vendor"
VENDOR_FILES = ["tailwindcss.js", "fontawesome-all.min.css", "echarts.min.js", "lucide.min.js"]
VENDOR_DIRS = ["webfonts"]


def _slugify(name: str) -> str:
    """目录名使用 ASCII，避免不同系统解压时中文乱码。"""
    ascii_part = re.sub(r"[^A-Za-z0-9-]+", "-", name).strip("-")
    return (ascii_part or "prototype").lower()


def _load_config(project: Path) -> dict:
    text = (project / "config.js").read_text(encoding="utf-8")
    match = re.search(r"window\.prototypeConfig\s*=\s*(\{.*\})\s*;?\s*$", text, re.DOTALL)
    if not match:
        raise ValueError("config.js 解析失败")
    raw = match.group(1)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        from app.prototype.core.project_config import js_object_to_json

        return json.loads(js_object_to_json(raw))


def _relative_prefix(page_path: str) -> str:
    depth = len(Path(page_path).parts) - 1
    return "../" * depth if depth else "./"


def _rewrite_assets(html: str, prefix: str) -> str:
    html = html.replace("/static/vendor/", f"{prefix}assets/vendor/")
    html = html.replace("/static/annotate.js", f"{prefix}assets/annotate.js")
    html = html.replace("/static/shell-bridge.js", f"{prefix}assets/shell-bridge.js")
    html = html.replace("/admin-shell-assets/", f"{prefix}assets/admin-shell/")
    return html


def _copy_vendor(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for name in VENDOR_FILES:
        src = VENDOR_DIR / name
        if src.exists():
            shutil.copy2(src, dest / name)
    for name in VENDOR_DIRS:
        src = VENDOR_DIR / name
        if src.is_dir():
            shutil.copytree(src, dest / name, dirs_exist_ok=True)

    # annotate.js / shell-bridge.js 与 vendor 同级放在 assets/ 下
    assets_dir = dest.parent if dest.name == "vendor" else dest
    for name in ("annotate.js", "shell-bridge.js"):
        src = paths.STATIC_DIR / name
        if src.exists():
            shutil.copy2(src, assets_dir / name)

    css = dest / "fontawesome-all.min.css"
    if css.exists():
        text = css.read_text(encoding="utf-8")
        text = text.replace("/static/vendor/webfonts/", "./webfonts/")
        css.write_text(text, encoding="utf-8")


_DEFAULT_CHANNEL_LABELS = {
    "admin": "管理后台",
    "mobile": "移动端",
    "screen": "数据大屏",
    "kiosk": "自助终端",
}
# 与在线 viewer 一致：后台/大屏/终端页在目录里带端角标，移动端不标
_CHANNEL_BADGES = {"admin": "后台", "mobile": "", "screen": "大屏", "kiosk": "终端"}


def _channel_of(route: dict) -> str:
    channel = str(route.get("channel") or "").strip().lower()
    if channel in ("admin", "mobile", "screen", "kiosk"):
        return channel
    prefix = str(route.get("id", ""))[:1].upper()
    if prefix == "M":
        return "mobile"
    if prefix == "C":
        return "screen"
    if prefix == "T":
        return "kiosk"
    return "admin"


def _visible_routes(routes: list[dict]) -> list[dict]:
    """与在线 viewer 一致：隐藏页不进导航（文件仍随包拷贝）。"""
    return [
        r
        for r in routes
        if not (r.get("navHidden") is True or r.get("nav") is False or r.get("hidden") is True)
    ]


def _build_nav_html(routes: list[dict]) -> str:
    """按「端 :: 模块」分组生成导航（对齐在线 viewer 的目录结构）。"""
    groups: dict[str, dict] = {}
    for route in _visible_routes(routes):
        channel = _channel_of(route)
        module = str(route.get("module") or "").strip()
        key = f"{channel}::{module}"
        group = groups.setdefault(
            key,
            {
                "channel": channel,
                "title": module or _DEFAULT_CHANNEL_LABELS[channel],
                "items": [],
            },
        )
        group["items"].append(route)
    nav_items: list[str] = []
    for group in groups.values():
        channel = group["channel"]
        badge = _CHANNEL_BADGES.get(channel, "")
        nav_items.append(
            f'<div class="nav-group"><div class="nav-title">{html.escape(group["title"])}</div>'
        )
        for route in group["items"]:
            rel_path = str(route.get("path") or "").removeprefix("./")
            title = str(route.get("title") or route.get("id") or "")
            badge_html = f'<span class="nav-badge">{badge}</span>' if badge else ""
            nav_items.append(
                f'<button class="nav-item" data-path="{html.escape(rel_path, quote=True)}" '
                f'data-channel="{channel}" '
                f'data-title="{html.escape(title, quote=True)}">'
                f"{html.escape(title)}{badge_html}</button>"
            )
        nav_items.append("</div>")
    return "".join(nav_items)


def _build_index(routes: list[dict], title: str) -> str:
    """渲染离线入口页：模板在 prototype_assets/viewer/offline_index.html。"""
    template = (paths.VIEWER_DIR / "offline_index.html").read_text(encoding="utf-8")
    return template.replace("__NAV_HTML__", _build_nav_html(routes)).replace(
        "__TITLE__", html.escape(title, quote=True)
    )


def _copy_project_pages(project: Path, target: Path, routes: list[dict]) -> int:
    page_count = 0
    for route in routes:
        rel = str(route.get("path") or "").removeprefix("./")
        if not rel:
            continue
        src = (project / rel).resolve()
        if project.resolve() not in src.parents or not src.is_file():
            continue
        # 与在线文件服务一致：补齐 annotate / 主题桥接脚本（幂等），再把绝对路径改写成相对路径
        html = _rewrite_assets(
            ensure_runtime_scripts(src.read_text(encoding="utf-8")), _relative_prefix(rel)
        )
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(html, encoding="utf-8")
        page_count += 1
    for rel_asset in ("pages/theme.css", "pages/components.js"):
        src_asset = project / rel_asset
        if src_asset.is_file():
            dest_asset = target / rel_asset
            dest_asset.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_asset, dest_asset)
    for extra in ("annotations.json", "theme.json", "components.json"):
        src = project / extra
        if src.is_file():
            shutil.copy2(src, target / extra)
    return page_count


def build_offline_dir(project: Path, target: Path, name: str = "") -> dict[str, int | str]:
    """把项目目录构建成可双击 index.html 浏览的离线目录。"""
    project = project.resolve()
    if not (project / "config.js").exists():
        raise FileNotFoundError(f"未找到 {project / 'config.js'}")
    config = _load_config(project)
    title = name or (config.get("project") or {}).get("name") or project.name
    routes = [r for r in (config.get("routes") or []) if isinstance(r, dict)]

    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)

    page_count = _copy_project_pages(project, target, routes)
    _copy_vendor(target / "assets" / "vendor")
    (target / "index.html").write_text(_build_index(routes, title), encoding="utf-8")

    mobile_count = sum(1 for r in routes if _channel_of(r) == "mobile")
    screen_count = sum(1 for r in routes if _channel_of(r) == "screen")
    kiosk_count = sum(1 for r in routes if _channel_of(r) == "kiosk")
    admin_count = max(0, page_count - mobile_count - screen_count - kiosk_count)
    (target / "README.txt").write_text(
        f"{title}\n{'=' * 40}\n\n"
        "打开方式：双击 index.html 即可，无需联网、无需启动服务。\n\n"
        f"页面总数：{page_count}"
        f"（管理后台 {admin_count} / 移动端 {mobile_count} / 数据大屏 {screen_count}"
        f" / 自助终端 {kiosk_count}）\n\n"
        "目录说明：\n"
        "  index.html          原型浏览入口（左侧导航切换页面）\n"
        "  pages/              各端页面 HTML、共享主题 theme.css 与共用组件 components.js\n"
        "  assets/vendor/      Tailwind、Lucide、FontAwesome、ECharts 本地资源\n",
        encoding="utf-8",
    )
    return {"title": title, "pages": page_count}


def _zip_dir(source: Path, target: Path) -> None:
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(source.parent))


def build_offline_zip_bytes(project: Path, name: str = "") -> tuple[bytes, int]:
    """在内存生成可双击浏览的离线 ZIP 字节流，返回 `(zip_bytes, page_count)`。"""
    with tempfile.TemporaryDirectory(prefix="proto-zip-") as tmp:
        tmp_root = Path(tmp)
        slug = _slugify(name or project.name)
        target = tmp_root / slug
        info = build_offline_dir(project, target, name=name)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(target.rglob("*")):
                if item.is_file() and not item.is_symlink():
                    zf.write(item, item.relative_to(tmp_root).as_posix())
        return buf.getvalue(), int(info["pages"])


def main() -> None:
    parser = argparse.ArgumentParser(description="打包原型为离线可分发 zip")
    parser.add_argument("--project", required=True, help="项目目录（含 config.js）")
    parser.add_argument("--out", default="dist", help="输出目录")
    parser.add_argument("--name", default="", help="项目名称，默认取 config.js")
    args = parser.parse_args()

    project = Path(args.project).resolve()
    config = _load_config(project)
    title = args.name or (config.get("project") or {}).get("name") or project.name
    slug = _slugify(title)
    out_root = Path(args.out).resolve()
    target = out_root / slug
    info = build_offline_dir(project, target, name=title)
    zip_path = out_root / f"{slug}.zip"
    _zip_dir(target, zip_path)
    size_mb = zip_path.stat().st_size / 1024 / 1024
    print(f"已打包 {info['pages']} 页 -> {target}")
    print(f"压缩包 -> {zip_path}（{size_mb:.1f} MB）")


if __name__ == "__main__":
    main()
