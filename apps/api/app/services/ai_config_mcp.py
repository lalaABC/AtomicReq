"""AI 配置的 MCP 服务器部分：mcp.json 的读写与脱敏展示。"""

from __future__ import annotations

from typing import Any

from app.prototype import paths
from app.services.ai_config_store import _read_json, _write_json
from app.services.ai_config_validation import (
    _MCP_NAME_RE,
    MCP_NAMES,
    ConfigError,
    _build_mcp_entry,
    _require,
)

MCP_PATH = paths.PI_AGENT_DIR / "mcp.json"

# 不把凭据回显给浏览器
_SECRET_KEYS = {"authorization", "api-key", "x-api-key", "token", "cookie"}


def _redact_headers(headers: Any) -> dict[str, str]:
    if not isinstance(headers, dict):
        return {}
    return {
        str(key): ("***" if str(key).lower() in _SECRET_KEYS else str(value))
        for key, value in headers.items()
    }


def load_mcp() -> dict[str, Any]:
    """返回给配置页的 MCP 服务器清单（凭据脱敏）。"""
    doc = _read_json(MCP_PATH, {"mcpServers": {}})
    servers = doc.get("mcpServers") or {}
    items = []
    for name, raw in servers.items():
        if not isinstance(raw, dict):
            continue
        items.append(
            {
                "name": name,
                "transport": "http" if raw.get("url") else "stdio",
                "command": raw.get("command") or "",
                "args": list(raw.get("args") or []),
                "url": raw.get("url") or "",
                "headers": _redact_headers(raw.get("headers")),
                "exposure": raw.get("exposure") or "codemode",
                "enabled": raw.get("enabled") is not False,
            }
        )
    # 路径可能被测试或 WORKSPACE_DIR 之外的方式覆盖，relative_to 失败时回退绝对路径
    try:
        shown_path = str(MCP_PATH.relative_to(paths.REPO_ROOT))
    except ValueError:
        shown_path = str(MCP_PATH)
    return {
        "servers": items,
        "count": len(items),
        "options": {"exposures": sorted(MCP_NAMES)},
        "path": shown_path,
    }


def save_mcp(payload: dict) -> dict[str, Any]:
    """整体替换 mcpServers。逐项校验，错误附带服务器名。"""
    raw_servers = payload.get("servers")
    if not isinstance(raw_servers, list):
        raise ConfigError("servers 必须是数组")

    clean: dict[str, Any] = {}
    for index, item in enumerate(raw_servers, 1):
        if not isinstance(item, dict):
            raise ConfigError(f"第 {index} 个服务器不是对象")
        name = _require(item.get("name"), f"第 {index} 个服务器的 name")
        if not _MCP_NAME_RE.match(name):
            raise ConfigError(f"服务器名不合法：{name}（字母数字、下划线、连字符）")
        if name in clean:
            raise ConfigError(f"服务器名重复：{name}")
        clean[name] = _build_mcp_entry(index, name, item)

    _write_json(MCP_PATH, {"mcpServers": clean})
    return {"ok": True, "data": load_mcp()}
