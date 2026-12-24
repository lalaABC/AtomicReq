"""原型共享组件包（pages/components.js 与 components.json）的校验、内联注入与目录格式化。

所有项目均通过本模块统一封装跨页共用 Light-DOM 组件与共享演示数据（window.ProtoKit），
复用与页面脚本完全一致的安全红线，兼容无同源沙箱 iframe 与离线 ZIP 双击预览。
"""

from __future__ import annotations

import re
from typing import Any

from app.prototype.html_security import HtmlValidationError, check_script_text

COMPONENTS_JS_REL = "pages/components.js"
COMPONENTS_META_NAME = "components.json"
MAX_COMPONENTS_JS_BYTES = 64 * 1024

_COMPONENTS_SCRIPT_RE = re.compile(
    r"<script\b[^>]*\bdata-proto-components\b[^>]*>.*?</script>",
    re.I | re.S,
)
_SCRIPT_CLOSE_RE = re.compile(r"</script", re.I)
_HEAD_CLOSE_RE = re.compile(r"</head>", re.I)
_BODY_CLOSE_RE = re.compile(r"</body>", re.I)


def validate_components_js(js_text: str) -> str:
    """校验共享组件脚本安全性与体积，返回清理后的 JS 文本。"""
    text = str(js_text or "").strip()
    if not text:
        raise HtmlValidationError("COMPONENTS_JS_EMPTY", "共享组件脚本不能为空")
    if len(text.encode("utf-8")) > MAX_COMPONENTS_JS_BYTES:
        raise HtmlValidationError(
            "COMPONENTS_JS_TOO_LARGE",
            f"共享组件脚本超出体积上限（{MAX_COMPONENTS_JS_BYTES // 1024} KB）",
        )
    if _SCRIPT_CLOSE_RE.search(text):
        raise HtmlValidationError("COMPONENTS_JS_UNSAFE", "共享组件脚本不能包含 </script> 闭合标签")
    check_script_text(text, "components.js")
    return text


def strip_components_script(doc: str) -> str:
    """剥离服务端自动内联的共享组件脚本段。"""
    return _COMPONENTS_SCRIPT_RE.sub("", str(doc or ""))


def inject_components_script(doc: str, components_js: str) -> str:
    """将共享组件脚本幂等内联至 <head> 末尾，供页面内脚本与 DOM 挂载直接调用。"""
    cleaned = strip_components_script(doc)
    source = str(components_js or "").strip()
    if not source:
        return cleaned
    tag = f"<script data-proto-components>\n{source}\n</script>"
    if _HEAD_CLOSE_RE.search(cleaned):
        return _HEAD_CLOSE_RE.sub(lambda _: f"\n{tag}\n</head>", cleaned, count=1)
    if _BODY_CLOSE_RE.search(cleaned):
        return _BODY_CLOSE_RE.sub(lambda _: f"\n{tag}\n</body>", cleaned, count=1)
    return f"{cleaned}\n{tag}\n"


def _string_list(raw: Any, *, limit: int = 12) -> list[str]:
    if not isinstance(raw, list):
        return []
    result: list[str] = []
    for item in raw:
        val = str(item or "").strip()
        if val and val not in result:
            result.append(val)
        if len(result) >= limit:
            break
    return result


def normalize_components_catalog(items: Any) -> list[dict[str, Any]]:
    """标准化共用组件目录元数据，去除脏字段并保持顺序稳定。"""
    if not isinstance(items, list):
        return []
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in items:
        if not isinstance(raw, dict):
            continue
        cid = str(raw.get("id") or "").strip()
        name = str(raw.get("name") or "").strip()
        if not cid or not name or cid in seen:
            continue
        seen.add(cid)
        entry: dict[str, Any] = {
            "id": cid,
            "name": name,
            "kind": str(raw.get("kind") or "block").strip() or "block",
            "usedBy": _string_list(raw.get("usedBy") or raw.get("used_by")),
            "description": str(raw.get("description") or "").strip(),
        }
        props = str(raw.get("props") or raw.get("usage") or "").strip()
        if props:
            entry["props"] = props
        normalized.append(entry)
    return normalized


def format_components_guide(meta: dict[str, Any] | None) -> str:
    """将 components.json 格式化为紧凑可读手册，注入单页生成与修订上下文。"""
    if not isinstance(meta, dict):
        return ""
    components = normalize_components_catalog(meta.get("components"))
    data_keys = _string_list(meta.get("dataKeys"), limit=20)
    notes = str(meta.get("notes") or "").strip()
    if not components and not data_keys and not notes:
        return ""
    lines = [
        "服务端已自动内联项目共享组件包（window.ProtoKit），"
        "严禁重复手写同类模块或另造冲突演示数据："
    ]
    if data_keys:
        lines.append(f"- 共享数据源 window.ProtoKit.DATA 键：{', '.join(data_keys)}")
    for item in components:
        used = f"（复用页：{', '.join(item['usedBy'])}）" if item["usedBy"] else ""
        props = f" | 用法：{item['props']}" if item.get("props") else ""
        desc = f" — {item['description']}" if item.get("description") else ""
        lines.append(f"- `{item['id']}` [{item['kind']}] {item['name']}{used}{props}{desc}")
    if notes:
        lines.append(f"- 约定说明：{notes}")
    return "\n".join(lines)
