"""原型预览路由的公共安全兜底、CSP、主题同步与壳层配置注入辅助模块。"""

from __future__ import annotations

import html as html_lib
import json
import re
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlmodel import Session

from app.models import Prototype
from app.prototype.core.project_config import (
    is_nav_hidden,
    iter_pages,
    page_channel,
    page_filename,
)
from app.services import project_service

_FORWARDED_HOST_RE = re.compile(
    r"(?:[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*|\[[0-9A-Fa-f:]+\])(?::\d{1,5})?"
)
_THEME_META_NAMES = ("theme.json", "design-token.json")
_PRIMARY_TOKEN_KEYS = ("--primary", "primary", "--color-primary", "colorPrimary")
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_CSS_VAR_HEX_RE = re.compile(r"(--[A-Za-z0-9_-]+)\s*:\s*(#[0-9a-fA-F]{6})\b")
_TAB_PREFIX_SPLIT_RE = re.compile(r"[·|｜/—–\-:：]")
_TAB_CONJ_SPLIT_RE = re.compile(r"[与及和、，,]")


def script_json(value: object) -> str:
    """把 JSON 安全地嵌进 <script>，避免 </script> 与 U+2028/9 提前终止。"""
    text = json.dumps(value, ensure_ascii=False)
    return (
        text.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _host_origin(request: Request) -> str:
    scheme = request.url.scheme or "http"
    netloc = request.url.netloc or "127.0.0.1"
    return f"{scheme}://{netloc}"


def _forwarded_origin(request: Request) -> str | None:
    """浏览器实际访问的 origin（经反代 / dev proxy 时与后端自身看到的不同）。"""
    host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    if not _FORWARDED_HOST_RE.fullmatch(host):
        return None
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if proto not in ("http", "https"):
        proto = request.url.scheme or "http"
    return f"{proto}://{host}"


def csp_origins(request: Request) -> list[str]:
    """后端自身 origin 与转发 origin 都进白名单（去重保序）。"""
    return list(dict.fromkeys(o for o in (_host_origin(request), _forwarded_origin(request)) if o))


def prototype_file_csp(request: Request) -> str:
    """无同源沙箱 iframe（origin=null）不能匹配 'self'，这里用宿主 origin 白名单。"""
    origins = " ".join(csp_origins(request))
    return (
        "default-src 'none'; "
        f"script-src {origins} 'unsafe-inline'; "
        f"style-src {origins} 'unsafe-inline'; "
        f"img-src {origins} https://picsum.photos https://fastly.picsum.photos data: blob:; "
        f"font-src {origins} data:; "
        "connect-src 'none'; "
        "frame-src 'none'; "
        "object-src 'none'; "
        "base-uri 'none'; "
        f"form-action {origins}"
    )


def fallback_html(
    status_code: int, title: str, message: str, *, notify_expired: bool = False
) -> HTMLResponse:
    """预览失效/越权/404 的干净中文兜底页；iframe 内不吐裸 JSON。"""
    notify = ""
    if notify_expired:
        notify = (
            "<script>try{window.parent.postMessage("
            "{source:'proto-fallback',type:'preview-expired'},'*');}catch(e){}</script>"
        )
    safe_title = html_lib.escape(title, quote=True)
    safe_message = html_lib.escape(message, quote=True)
    doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{safe_title}</title>
<style>
body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
background:#f1f5f9;color:#0f172a;
font-family:system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif}}
.card{{text-align:center;padding:40px 48px;background:#fff;border-radius:12px;
box-shadow:0 4px 16px rgba(15,23,42,.08);max-width:420px}}
h1{{font-size:18px;margin:0 0 12px}}
p{{font-size:14px;color:#64748b;margin:0 0 20px;line-height:1.6}}
button{{padding:8px 20px;font-size:14px;border:0;border-radius:6px;
background:#2563eb;color:#fff;cursor:pointer}}
</style>
</head>
<body>
<div class="card">
<h1>{safe_title}</h1>
<p>{safe_message}</p>
<button onclick="location.reload()">重新加载</button>
</div>
{notify}
</body>
</html>"""
    return HTMLResponse(content=doc, status_code=status_code, headers={"Cache-Control": "no-store"})


def respond_with_fallback(exc: HTTPException) -> HTMLResponse:
    detail = exc.detail if isinstance(exc.detail, dict) else {}
    if exc.status_code == 401:
        return fallback_html(
            401,
            "预览会话已失效",
            str(detail.get("message") or "预览会话已过期，请在工作台重新打开预览。"),
            notify_expired=True,
        )
    if exc.status_code == 403:
        return fallback_html(
            403,
            "无权访问该原型",
            str(detail.get("message") or "当前账号无权访问该原型预览。"),
        )
    return fallback_html(404, "页面不存在", "该原型页面不存在或已被删除。")


def _hex_to_hsl_triple(hex_color: str) -> str:
    """'#1B5FAA' -> '212 100% 45%'（Vben 后台壳 --primary 三元组格式）。"""
    value = hex_color.lstrip("#")
    r, g, b = (int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))
    mx, mn = max(r, g, b), min(r, g, b)
    lightness = (mx + mn) / 2
    hue = sat = 0.0
    if mx != mn:
        delta = mx - mn
        sat = delta / (2 - mx - mn) if lightness > 0.5 else delta / (mx + mn)
        if mx == r:
            hue = (g - b) / delta + (6 if g < b else 0)
        elif mx == g:
            hue = (b - r) / delta + 2
        else:
            hue = (r - g) / delta + 4
        hue /= 6
    return f"{round(hue * 360)} {round(sat * 100)}% {round(lightness * 100)}%"


def _theme_css_accents(root: Path) -> tuple[str, str]:
    """从 pages/theme.css 提取主色与浅色胶囊底（优先深一档主色以保证白底可读性）。"""
    theme_css = root / "pages" / "theme.css"
    try:
        content = theme_css.read_text(encoding="utf-8")
    except OSError:
        return "", ""
    vars_map = {m.group(1).lower(): m.group(2) for m in _CSS_VAR_HEX_RE.finditer(content)}
    accent = (
        vars_map.get("--color-primary-deep")
        or vars_map.get("--color-primary")
        or vars_map.get("--primary")
        or ""
    )
    accent_soft = vars_map.get("--color-primary-soft") or vars_map.get("--primary-soft") or ""
    return accent, accent_soft


def project_theme_preferences(root: Path) -> dict:
    """读项目主题主色（优先 theme.json，回退解析 pages/theme.css），供后台与移动端壳同步配色。"""
    accent = ""
    accent_soft = ""
    for name in _THEME_META_NAMES:
        try:
            meta = json.loads((root / name).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        tokens = meta.get("tokens") if isinstance(meta, dict) else None
        if not isinstance(tokens, dict):
            continue
        for key in _PRIMARY_TOKEN_KEYS:
            value = tokens.get(key)
            if isinstance(value, str) and _HEX_COLOR_RE.fullmatch(value.strip()):
                accent = value.strip()
                break
        if accent:
            break
    if not accent:
        accent, accent_soft = _theme_css_accents(root)
    if not accent:
        return {}
    theme: dict[str, str] = {
        "colorPrimary": _hex_to_hsl_triple(accent),
        "accentHex": accent,
        "builtinType": "custom",
    }
    if accent_soft:
        theme["accentSoftHex"] = accent_soft
    return {"theme": theme}


def mobile_variant_for(prototype: Prototype, session: Session) -> str:
    """按项目 endpoints 判定移动端壳形态：app / h5 / miniapp。"""
    if not prototype.project_id:
        return "miniapp"
    try:
        project = project_service.require_project(
            session, prototype.project_id, prototype.tenant_id
        )
    except HTTPException:
        return "miniapp"
    endpoints = [str(item) for item in (project.endpoints or []) if str(item).strip()]
    has_miniapp = any("小程序" in ep for ep in endpoints)
    if any("原生 App" in ep for ep in endpoints) and not has_miniapp:
        return "app"
    if any("客户 H5" in ep for ep in endpoints) and not has_miniapp:
        return "h5"
    return "miniapp"


_MOBILE_ICON_HINTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("首页", "主页", "工作台", "总览", "商城", "发现", "广场"), "home"),
    (("商品", "选购", "点单", "报货", "购物", "商城", "货架", "菜单"), "shopping-bag"),
    (("购物车", "购物袋", "结算", "下单", "支付", "收银"), "credit-card"),
    (("退款", "售后", "退货", "维权", "客服"), "rotate-ccw"),
    (("订单", "单据", "账单", "预约", "明细", "记录"), "clipboard-list"),
    (("物流", "配送", "运单", "签收", "发货", "运输"), "truck"),
    (("巡检", "巡店", "扫码", "盘点", "库存", "仓"), "scan-line"),
    (("消息", "通知", "提醒", "会话", "沟通"), "bell"),
    (("审批", "审核", "待办", "任务", "工单"), "check-square"),
    (("报表", "统计", "分析", "数据", "看板"), "bar-chart-3"),
    (("我的", "个人", "会员", "中心", "设置", "门店"), "user-round"),
)


def _infer_mobile_icon(title: str, raw_icon: object) -> str:
    icon = str(raw_icon or "").strip()
    if icon:
        return icon
    text = str(title or "")
    for keywords, lucide_name in _MOBILE_ICON_HINTS:
        if any(kw in text for kw in keywords):
            return lucide_name
    return "layout-grid"


_TAB_INFO_KEYWORDS = ("提示", "说明", "口径", "规则", "须知", "公告")
_TAB_STRIP_SUFFIXES = (
    "详情页",
    "列表页",
    "展示页",
    "管理页",
    "页面",
    "中心",
    "信息",
    "列表",
    "管理",
)


def _trim_long_tab_label(text: str) -> str:
    if text.endswith(("首页", "主页")):
        return "首页"
    if text.endswith(("我的", "个人中心")):
        return "我的"
    head = _TAB_CONJ_SPLIT_RE.split(text)[0].strip()
    if any(kw in text for kw in _TAB_INFO_KEYWORDS):
        if head.startswith("价格"):
            return "价格说明"
        return head if len(head) <= 4 else "说明"
    if 2 <= len(head) <= 4:
        return head
    for suffix in _TAB_STRIP_SUFFIXES:
        if text.endswith(suffix) and 2 <= len(text) - len(suffix) <= 4:
            return text[: -len(suffix)]
    return head[:4] if len(head) >= 2 else text[:4]


def _compact_tab_label(title: str, explicit: object = None) -> str:
    """将长页面标题收敛为 2~4 字的 App 底部 Tab 短标签（顶栏仍展示完整标题）。"""
    if custom := str(explicit or "").strip():
        return custom[:6]
    text = str(title or "").strip()
    if not text:
        return "页面"
    parts = [p.strip() for p in _TAB_PREFIX_SPLIT_RE.split(text) if p.strip()]
    text = parts[-1] if parts else text
    return text if len(text) <= 4 else _trim_long_tab_label(text)


_TAB_HOME_KEYWORDS = ("首页", "主页", "工作台", "总览")
_TAB_PROFILE_EXACT = frozenset(
    {"我的", "个人", "个人中心", "个人主页", "个人资料", "我的主页", "账户", "设置"}
)
_TAB_PROFILE_SUFFIXES = ("个人中心", "个人主页", "个人资料", "我的主页", "账户中心", "账户设置")
_TAB_SECONDARY_KEYWORDS = (
    "管理",
    "维护",
    "配置",
    "审批",
    "审核",
    "测评",
    "详情",
    "记录",
    "表单",
    "编辑",
)


def _mobile_tab_sort_key(item: dict[str, object], index: int) -> tuple[int, int, int]:
    """按原生 App 惯例排底栏顺序：显式 tabOrder 优先，否则首页首位、核心居中、个人中心末位。"""
    explicit_order = item.get("tabOrder")
    if isinstance(explicit_order, int | float):
        return (0, int(explicit_order), index)
    title = str(item.get("title") or "").strip()
    label = str(item.get("tabLabel") or "").strip()
    if any(kw in title or kw in label for kw in _TAB_HOME_KEYWORDS):
        return (1, 0, index)
    if (
        title in _TAB_PROFILE_EXACT
        or label in _TAB_PROFILE_EXACT
        or title.endswith(_TAB_PROFILE_SUFFIXES)
        or label.endswith(_TAB_PROFILE_SUFFIXES)
    ):
        return (1, 3, index)
    if any(kw in title or kw in label for kw in _TAB_SECONDARY_KEYWORDS):
        return (1, 2, index)
    return (1, 1, index)


def build_mobile_nav_items(config: dict) -> list[dict[str, object]]:
    """提取 channel == mobile 的页面项供 mobile-shell 渲染 TabBar 与标题（按 App 导航惯例排序）。"""
    nav_items: list[dict[str, object]] = []
    for _mod_title, mod_type, item in iter_pages(config):
        if page_channel(mod_type, item) != "mobile":
            continue
        pid = str(item.get("id") or "").strip()
        if not pid:
            continue
        title = str(item.get("title") or item.get("name") or pid)
        nav_entry: dict[str, object] = {
            "id": pid,
            "title": title,
            "tabLabel": _compact_tab_label(title, item.get("tabLabel")),
            "file": page_filename(item),
            "icon": _infer_mobile_icon(title, item.get("icon")),
            "navHidden": is_nav_hidden(item),
        }
        if isinstance(item.get("tabOrder"), int | float):
            nav_entry["tabOrder"] = int(item["tabOrder"])
        nav_items.append(nav_entry)
    # 仅重排可见底栏入口的相对槽位，保留 navHidden 独立页原本的位置索引
    visible_positions = [idx for idx, item in enumerate(nav_items) if not item["navHidden"]]
    sorted_visible = [
        item
        for _, item in sorted(
            ((idx, nav_items[idx]) for idx in visible_positions),
            key=lambda pair: _mobile_tab_sort_key(pair[1], pair[0]),
        )
    ]
    for pos, sorted_item in zip(visible_positions, sorted_visible, strict=True):
        nav_items[pos] = sorted_item
    return nav_items


def inject_shell_cfg(shell_html: str, global_name: str, cfg: dict[str, object]) -> str:
    """将壳配置 JSON 安全注入 HTML 的全局配置脚本位。"""
    injection = f"window.{global_name} = {script_json(cfg)};"
    placeholder = f"window.{global_name} = window.{global_name} || {{"
    if placeholder in shell_html:
        return shell_html.replace(placeholder, f"{injection}\n{placeholder}", 1)
    if "<head>" in shell_html:
        return shell_html.replace("<head>", f"<head>\n<script>{injection}</script>", 1)
    if "</head>" in shell_html:
        return shell_html.replace("</head>", f"<script>{injection}</script>\n</head>", 1)
    return f"<script>{injection}</script>\n{shell_html}"
