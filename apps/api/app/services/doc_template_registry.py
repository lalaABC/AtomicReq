"""文档模板注册表：内置精简 SRS 母版 + 磁盘持久化自定义 Word 模板。

参考 data/ai/prompts/ 的存储约定，上传的自定义模板保存在 data/doc_templates/ 下，
支持需求规格说明书（srs）、确认书（confirmation）、合同（contract）及其他（other）。
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from app.core.errors import bad_request, not_found
from app.services.docx_template_service import (
    DEFAULT_SRS_TEMPLATE,
    TEMPLATE_VARIABLES_DOC,
    validate_docx_template,
)

TemplateDocType = Literal["srs", "confirmation", "contract", "other"]

DOC_TYPE_LABELS: dict[str, str] = {
    "srs": "需求规格说明书",
    "confirmation": "确认书",
    "contract": "合同",
    "other": "其他文档",
}

BUILTIN_SRS_ID = "builtin-srs-standard"
_MAX_TEMPLATE_BYTES = 10 * 1024 * 1024
_REPO_ROOT = Path(__file__).resolve().parents[4]
_STORE_DIR = _REPO_ROOT / "data" / "doc_templates"
_REGISTRY_FILE = _STORE_DIR / "registry.json"
_SAFE_NAME_RE = re.compile(r'[\\/:*?"<>|\r\n]+')


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _ensure_dir() -> None:
    _STORE_DIR.mkdir(parents=True, exist_ok=True)


def _read_registry() -> dict[str, Any]:
    if not _REGISTRY_FILE.exists():
        return {"defaults": {"srs": BUILTIN_SRS_ID}, "items": []}
    try:
        data = json.loads(_REGISTRY_FILE.read_text("utf-8"))
        if not isinstance(data, dict):
            return {"defaults": {"srs": BUILTIN_SRS_ID}, "items": []}
        raw_defaults = data.get("defaults")
        defaults: dict[str, str] = (
            {str(k): str(v) for k, v in raw_defaults.items()}
            if isinstance(raw_defaults, dict)
            else {}
        )
        raw_items = data.get("items")
        items: list[dict[str, Any]] = raw_items if isinstance(raw_items, list) else []
        defaults.setdefault("srs", BUILTIN_SRS_ID)
        return {"defaults": defaults, "items": items}
    except Exception:
        return {"defaults": {"srs": BUILTIN_SRS_ID}, "items": []}


def _write_registry(data: dict[str, Any]) -> None:
    _ensure_dir()
    _REGISTRY_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


def _builtin_srs_entry(default_id: str | None) -> dict[str, Any]:
    size = DEFAULT_SRS_TEMPLATE.stat().st_size if DEFAULT_SRS_TEMPLATE.exists() else 0
    variables = (
        validate_docx_template(DEFAULT_SRS_TEMPLATE.read_bytes()).get("variables", [])
        if DEFAULT_SRS_TEMPLATE.exists()
        else []
    )
    return {
        "id": BUILTIN_SRS_ID,
        "name": "精简标准 SRS 母版（内置）",
        "doc_type": "srs",
        "doc_type_label": DOC_TYPE_LABELS["srs"],
        "description": (
            "5 章 8 表整齐版式，含封面、文档控制与目录、功能表、非功能总表、"
            "验收追踪、TBD 与按需流程图。"
        ),
        "filename": "srs_standard_template.docx",
        "size": size,
        "variables": variables,
        "builtin": True,
        "is_default": default_id == BUILTIN_SRS_ID,
        "updated_at": "",
    }


def list_templates(doc_type: str | None = None) -> dict[str, Any]:
    reg = _read_registry()
    defaults: dict[str, str] = reg["defaults"]
    items: list[dict[str, Any]] = [_builtin_srs_entry(defaults.get("srs"))]
    for raw in reg["items"]:
        if not isinstance(raw, dict) or not raw.get("id"):
            continue
        item_type = str(raw.get("doc_type") or "other")
        items.append(
            {
                "id": str(raw["id"]),
                "name": str(raw.get("name") or "未命名模板"),
                "doc_type": item_type,
                "doc_type_label": DOC_TYPE_LABELS.get(item_type, "其他文档"),
                "description": str(raw.get("description") or ""),
                "filename": str(raw.get("filename") or f"{raw['id']}.docx"),
                "size": int(raw.get("size") or 0),
                "variables": list(raw.get("variables") or []),
                "builtin": False,
                "is_default": defaults.get(item_type) == str(raw["id"]),
                "updated_at": str(raw.get("updated_at") or ""),
            }
        )
    if doc_type and doc_type in DOC_TYPE_LABELS:
        items = [it for it in items if it["doc_type"] == doc_type]
    return {
        "items": items,
        "doc_types": [{"value": key, "label": label} for key, label in DOC_TYPE_LABELS.items()],
        "variables": [
            {"name": key, "description": desc} for key, desc in TEMPLATE_VARIABLES_DOC.items()
        ],
    }


def save_template(
    *,
    name: str,
    doc_type: TemplateDocType,
    filename: str,
    raw_bytes: bytes,
    description: str = "",
    set_default: bool = False,
) -> dict[str, Any]:
    clean_name = name.strip()
    if not clean_name:
        raise bad_request("INVALID_TEMPLATE_NAME", "请填写模板名称")
    if not filename.lower().endswith(".docx"):
        raise bad_request("INVALID_TEMPLATE_FORMAT", "仅支持上传 .docx 格式的 Word 模板")
    if not raw_bytes:
        raise bad_request("EMPTY_TEMPLATE_FILE", "上传的模板文件为空")
    if len(raw_bytes) > _MAX_TEMPLATE_BYTES:
        raise bad_request("TEMPLATE_TOO_LARGE", "模板文件不能超过 10MB")

    check = validate_docx_template(raw_bytes)
    if not check["valid"]:
        raise bad_request("INVALID_TEMPLATE_SYNTAX", check["error"] or "模板占位符校验失败")

    _ensure_dir()
    template_id = f"tpl-{uuid4().hex[:12]}"
    safe_filename = _SAFE_NAME_RE.sub("_", filename).strip("_") or f"{template_id}.docx"
    (_STORE_DIR / f"{template_id}.docx").write_bytes(raw_bytes)

    reg = _read_registry()
    entry = {
        "id": template_id,
        "name": clean_name,
        "doc_type": doc_type,
        "description": description.strip(),
        "filename": safe_filename,
        "size": len(raw_bytes),
        "variables": check["variables"],
        "updated_at": _now_iso(),
    }
    reg["items"].insert(0, entry)
    if set_default or not reg["defaults"].get(doc_type):
        reg["defaults"][doc_type] = template_id
    _write_registry(reg)
    return {
        **entry,
        "doc_type_label": DOC_TYPE_LABELS[doc_type],
        "builtin": False,
        "is_default": reg["defaults"].get(doc_type) == template_id,
    }


def set_default_template(template_id: str) -> dict[str, Any]:
    reg = _read_registry()
    if template_id == BUILTIN_SRS_ID:
        reg["defaults"]["srs"] = BUILTIN_SRS_ID
        _write_registry(reg)
        return _builtin_srs_entry(BUILTIN_SRS_ID)
    target = next((it for it in reg["items"] if it.get("id") == template_id), None)
    if not target:
        raise not_found("模板", template_id)
    doc_type = str(target.get("doc_type") or "other")
    reg["defaults"][doc_type] = template_id
    _write_registry(reg)
    return {
        **target,
        "doc_type_label": DOC_TYPE_LABELS.get(doc_type, "其他文档"),
        "builtin": False,
        "is_default": True,
    }


def delete_template(template_id: str) -> None:
    if template_id == BUILTIN_SRS_ID:
        raise bad_request("CANNOT_DELETE_BUILTIN", "内置标准母版不可删除")
    reg = _read_registry()
    target = next((it for it in reg["items"] if it.get("id") == template_id), None)
    if not target:
        raise not_found("模板", template_id)
    reg["items"] = [it for it in reg["items"] if it.get("id") != template_id]
    doc_type = str(target.get("doc_type") or "other")
    if reg["defaults"].get(doc_type) == template_id:
        if doc_type == "srs":
            reg["defaults"]["srs"] = BUILTIN_SRS_ID
        else:
            remaining = [it["id"] for it in reg["items"] if it.get("doc_type") == doc_type]
            if remaining:
                reg["defaults"][doc_type] = remaining[0]
            else:
                reg["defaults"].pop(doc_type, None)
    _write_registry(reg)
    file_path = _STORE_DIR / f"{template_id}.docx"
    if file_path.exists():
        file_path.unlink()


def get_template_file(template_id: str) -> tuple[Path, str]:
    if template_id == BUILTIN_SRS_ID:
        return DEFAULT_SRS_TEMPLATE, "srs_standard_template.docx"
    reg = _read_registry()
    target = next((it for it in reg["items"] if it.get("id") == template_id), None)
    if not target:
        raise not_found("模板", template_id)
    file_path = _STORE_DIR / f"{template_id}.docx"
    if not file_path.exists():
        raise not_found("模板文件", template_id)
    return file_path, str(target.get("filename") or f"{template_id}.docx")


def resolve_template_path(template_id: str | None = None, doc_type: str = "srs") -> Path:
    """按指定 ID 或类型默认模板解析本地 .docx 路径，兜底使用内置 SRS 母版。"""
    if template_id:
        path, _ = get_template_file(template_id)
        return path
    reg = _read_registry()
    default_id = reg["defaults"].get(doc_type)
    if default_id and default_id != BUILTIN_SRS_ID:
        candidate = _STORE_DIR / f"{default_id}.docx"
        if candidate.exists():
            return candidate
    return DEFAULT_SRS_TEMPLATE
