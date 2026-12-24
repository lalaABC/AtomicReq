"""原型页面分端路由与渲染器抽象（预留 PC 管理后台 JSON Runner 确定性生成接口）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

PageRendererKind = Literal["llm", "json-runner"]

_CHANNEL_AGENT_MAP: dict[str, str] = {
    "mobile": "prototype-mobile-agent",
    "admin": "prototype-admin-agent",
    "screen": "prototype-screen-agent",
    "kiosk": "prototype-admin-agent",
}

_AGENT_PROMPT_MAP: dict[str, str] = {
    "prototype-agent": "system",
    "prototype-mobile-agent": "prototype-mobile",
    "prototype-admin-agent": "prototype-admin",
    "prototype-screen-agent": "prototype-screen",
}


def channel_for_page(page_id: str, raw_channel: str = "") -> str:
    """根据显式 channel 或页面编号前缀推导标准业务端。"""
    ch = str(raw_channel or "").strip().lower()
    if ch in ("admin", "mobile", "screen", "kiosk"):
        return ch
    if ch == "client":
        return "mobile"
    prefix = str(page_id or "").strip()[:1].upper()
    if prefix == "M":
        return "mobile"
    if prefix == "C":
        return "screen"
    if prefix == "T":
        return "kiosk"
    return "admin"


def agent_id_for_channel(channel_or_page_id: str, raw_channel: str = "") -> str:
    """按业务端标识或页面编号路由到专职原型生成智能体。"""
    token = str(channel_or_page_id or "").strip().lower()
    if token in ("admin", "mobile", "screen", "kiosk"):
        ch = token
    elif token == "client":
        ch = "mobile"
    else:
        ch = channel_for_page(channel_or_page_id, raw_channel)
    return _CHANNEL_AGENT_MAP.get(ch, "prototype-admin-agent")


def prompt_id_for_agent(agent_id: str) -> str:
    """把原型系列智能体标识映射到对应的已发布提示词 id。"""
    return _AGENT_PROMPT_MAP.get(agent_id, "system")


@dataclass(frozen=True)
class AdminPageSchema:
    """预留给未来 PC 管理后台 JSON Runner 的结构化页面描述协议。"""

    page_id: str
    title: str
    module: str
    pattern: Literal["table", "form", "detail", "dashboard"] = "table"
    columns: list[dict[str, Any]] = field(default_factory=list)
    filters: list[dict[str, Any]] = field(default_factory=list)
    fields: list[dict[str, Any]] = field(default_factory=list)
    actions: list[str] = field(default_factory=list)


def resolve_page_renderer(
    page_id: str,
    page_meta: dict[str, Any] | None = None,
    *,
    raw_channel: str = "",
) -> PageRendererKind:
    """决定页面渲染方式：移动端与大屏固定走 llm；PC 管理后台预留 json-runner 入口。"""
    ch = channel_for_page(page_id, raw_channel)
    if ch != "admin":
        return "llm"
    meta = page_meta if isinstance(page_meta, dict) else {}
    if meta.get("renderer") == "json-runner" and isinstance(meta.get("schema"), dict):
        return "json-runner"
    return "llm"


def render_admin_json_page(schema: AdminPageSchema) -> str:
    """PC 管理后台 JSON Runner 确定性渲染入口（第一期占位实现，确保同过 html_guard 契约）。"""
    raise NotImplementedError(
        f"JSON Runner 模板渲染器尚未接入（page={schema.page_id}, pattern={schema.pattern}），"
        "请走 prototype-admin-agent（renderer=llm）"
    )
