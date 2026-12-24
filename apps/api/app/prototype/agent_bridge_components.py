"""原型共享组件包（pages/components.js 与 components.json）的桥接读写动作。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.prototype import components_guard, html_guard
from app.prototype.bridge_context import BridgeError, require_context


def read_components_js(output: Path) -> str:
    path = output / components_guard.COMPONENTS_JS_REL
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def read_components_meta(output: Path) -> dict[str, Any]:
    path = output / components_guard.COMPONENTS_META_NAME
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def action_write_components(payload: dict[str, Any]) -> dict[str, Any]:
    """校验并落盘项目共享组件脚本（pages/components.js）与目录清单（components.json）。"""
    if not payload.get("planApproved"):
        raise BridgeError(
            "未获确认：write_components 需要 planApproved=true。"
            "请先以规划模式产出方案，由用户确认后再执行写入。"
        )
    ctx = require_context()
    output = ctx.output
    try:
        clean_js = components_guard.validate_components_js(str(payload.get("js") or ""))
    except html_guard.HtmlValidationError as exc:
        raise BridgeError(f"{exc.code}: {exc.message}") from exc

    components = components_guard.normalize_components_catalog(payload.get("components"))
    raw_keys = payload.get("dataKeys")
    data_keys = (
        [str(k).strip() for k in raw_keys if str(k).strip()][:20]
        if isinstance(raw_keys, list)
        else []
    )
    meta: dict[str, Any] = {
        "version": "1",
        "dataKeys": data_keys,
        "components": components,
        "notes": str(payload.get("notes") or "").strip(),
    }

    js_path = output / components_guard.COMPONENTS_JS_REL
    js_path.parent.mkdir(parents=True, exist_ok=True)
    js_path.write_text(clean_js + "\n", encoding="utf-8")
    (output / components_guard.COMPONENTS_META_NAME).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return {
        "ok": True,
        "data": {
            "componentsFile": str(js_path),
            "bytes": len(clean_js.encode("utf-8")),
            "count": len(components),
            "dataKeys": data_keys,
            "components": components,
        },
    }


def action_read_components(payload: dict[str, Any]) -> dict[str, Any]:
    """读取当前原型的共享组件脚本、元数据与紧凑使用手册（供编排器与单页修订复用）。"""
    ctx = require_context()
    output = ctx.output
    meta = read_components_meta(output)
    return {
        "ok": True,
        "data": {
            "js": read_components_js(output),
            "meta": meta,
            "guide": components_guard.format_components_guide(meta),
        },
    }
