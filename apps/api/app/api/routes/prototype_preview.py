"""原型预览：viewer / admin-shell / mobile-shell 与页面文件服务。

这组路由不走 `/api/v1`，因为它们要直接给 iframe 加载。鉴权用短时预览
cookie（见 `app.prototype.preview_token`），而不是 Bearer header。
页面文件强制附加基于宿主 origin 的严格 CSP（适配无同源沙箱 iframe）。
"""

from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from sqlmodel import Session

from app.api.deps import SessionDep
from app.core.actor import Actor
from app.core.tenancy import bind_tenant
from app.models import Prototype
from app.prototype import paths, preview_helpers
from app.prototype.core.project_config import build_nav_groups, parse_config_js
from app.prototype.html_guard import ensure_runtime_scripts
from app.prototype.preview_token import COOKIE_NAME, verify_preview_token
from app.services import auth_service, prototype_run_service, prototype_service

router = APIRouter()


def _prototype_dir(prototype: Prototype) -> Path:
    return prototype_service.dir_for(prototype)


def _preview_forbidden() -> HTTPException:
    return HTTPException(
        status_code=403,
        detail={"code": "PREVIEW_FORBIDDEN", "message": "无权访问该原型"},
    )


def require_preview(request: Request, session: Session) -> Prototype:
    payload = verify_preview_token(request.cookies.get(COOKIE_NAME))
    if payload is None:
        raise HTTPException(
            status_code=401,
            detail={"code": "PREVIEW_REQUIRED", "message": "预览会话已失效，请重新打开预览"},
        )
    tenant_id = str(payload.get("tenant_id"))
    prototype_id = str(payload.get("prototype_id"))
    user_id = str(payload.get("user_id") or "")
    if not user_id:
        raise _preview_forbidden()
    bind_tenant(session, tenant_id)
    user = auth_service.get_user(session, user_id)
    if user is None or user.tenant_id != tenant_id or not user.is_active:
        raise _preview_forbidden()
    prototype = prototype_run_service.find_prototype(session, prototype_id)
    if prototype is None or prototype.tenant_id != tenant_id:
        raise _preview_forbidden()
    actor = Actor(
        user_id=user.id,
        tenant_id=user.tenant_id,
        role=user.role,
        name=user.display_name,
        email=user.email,
        department=user.department,
    )
    try:
        prototype_service.require_prototype_access(session, prototype, actor)
    except HTTPException as exc:
        raise _preview_forbidden() from exc
    return prototype


def _resolve_preview_root(prototype: Prototype, run_id: str, session: Session) -> tuple[Path, str]:
    """解析预览根目录：生成中优先读 staging 目录，校验失效或清理后自动回退正式目录。"""
    base = _prototype_dir(prototype)
    clean_run_id = str(run_id or "").strip()
    if not clean_run_id or not paths._SAFE_ID.fullmatch(clean_run_id):
        return base, ""
    try:
        run = prototype_run_service.require_run(session, prototype, clean_run_id)
    except HTTPException:
        return base, ""
    if run.prototype_id != prototype.id or run.tenant_id != prototype.tenant_id:
        return base, ""
    stage_dir = (base / paths.STAGING_DIR_NAME / clean_run_id).resolve()
    base_resolved = base.resolve()
    if stage_dir.is_relative_to(base_resolved) and stage_dir.is_dir():
        return stage_dir, clean_run_id
    return base, ""


def _config_for(root: Path) -> dict:
    config_path = root / "config.js"
    if not config_path.exists():
        raise HTTPException(status_code=404, detail="config.js not found")
    return parse_config_js(config_path)


def _require_matched_preview(
    prototype_id: str, request: Request, session: Session
) -> tuple[Prototype | None, HTMLResponse | None]:
    try:
        prototype = require_preview(request, session)
    except HTTPException as exc:
        return None, preview_helpers.respond_with_fallback(exc)
    if prototype.id != prototype_id:
        return None, preview_helpers.respond_with_fallback(HTTPException(status_code=404))
    return prototype, None


@router.get("/prototype-viewer/{prototype_id}", response_class=HTMLResponse)
def viewer(
    prototype_id: str,
    request: Request,
    session: SessionDep,
    page: str = "",
    annotate: str = "",
    embed: str = "",
    run_id: str = "",
) -> HTMLResponse:
    prototype, err_resp = _require_matched_preview(prototype_id, request, session)
    if err_resp is not None or prototype is None:
        return err_resp or preview_helpers.respond_with_fallback(HTTPException(status_code=404))
    root, active_run_id = _resolve_preview_root(prototype, run_id, session)
    config_path = root / "config.js"
    if not config_path.exists():
        return preview_helpers.respond_with_fallback(HTTPException(status_code=404))
    config_text = config_path.read_text(encoding="utf-8").replace("</", "<\\/")

    html = (paths.VIEWER_DIR / "prototype.html").read_text(encoding="utf-8")
    if embed == "1":
        html = html.replace('<html lang="zh-CN">', '<html lang="zh-CN" data-embed="1">', 1)
    html = html.replace(
        '<script src="./config.js"></script>', f"<script>\n{config_text}\n</script>", 1
    )
    ctx = {
        "uid": prototype.tenant_id,
        "pid": prototype.id,
        "page": page,
        "annotate": annotate == "1",
        "embed": embed == "1",
        "runId": active_run_id,
    }
    injection = (
        f'<base href="/prototype-files/{prototype.id}/">'
        f"<script>window.__PROTO_CTX__ = {preview_helpers.script_json(ctx)};</script>\n</head>"
    )
    html = html.replace("</head>", injection, 1)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


@router.get("/prototype-admin/{prototype_id}", response_class=HTMLResponse)
def admin_preview(
    prototype_id: str,
    request: Request,
    session: SessionDep,
    page: str = "",
    annotate: str = "",
    run_id: str = "",
) -> HTMLResponse:
    prototype, err_resp = _require_matched_preview(prototype_id, request, session)
    if err_resp is not None or prototype is None:
        return err_resp or preview_helpers.respond_with_fallback(HTTPException(status_code=404))

    shell_path = paths.ADMIN_SHELL_DIR / "admin-shell.html"
    if not shell_path.exists():
        raise HTTPException(status_code=500, detail="admin-shell.html not found")

    root, active_run_id = _resolve_preview_root(prototype, run_id, session)
    config = _config_for(root)
    project = config.get("project") or {}
    nav_groups = build_nav_groups(config)
    initial_page = page
    if not initial_page and nav_groups:
        items = nav_groups[0].get("items") or []
        if items:
            initial_page = items[0]["id"]

    shell_cfg: dict[str, object] = {
        "uid": prototype.tenant_id,
        "pid": prototype.id,
        "filesBase": f"/prototype-files/{prototype.id}/",
        "projectTitle": project.get("name") or project.get("title") or prototype.name,
        "initialPage": initial_page,
        "navGroups": nav_groups,
        "annotate": annotate == "1",
        "explicitPage": bool(page),
        "preferences": preview_helpers.project_theme_preferences(root),
        "runId": active_run_id,
    }

    shell_html = preview_helpers.inject_shell_cfg(
        shell_path.read_text(encoding="utf-8"), "__ADMIN_SHELL_CFG__", shell_cfg
    )
    return HTMLResponse(content=shell_html, headers={"Cache-Control": "no-store"})


@router.get("/prototype-mobile/{prototype_id}", response_class=HTMLResponse)
def mobile_preview(
    prototype_id: str,
    request: Request,
    session: SessionDep,
    page: str = "",
    annotate: str = "",
    run_id: str = "",
) -> HTMLResponse:
    prototype, err_resp = _require_matched_preview(prototype_id, request, session)
    if err_resp is not None or prototype is None:
        return err_resp or preview_helpers.respond_with_fallback(HTTPException(status_code=404))

    shell_path = paths.MOBILE_SHELL_DIR / "mobile-shell.html"
    if not shell_path.exists():
        raise HTTPException(status_code=500, detail="mobile-shell.html not found")

    root, active_run_id = _resolve_preview_root(prototype, run_id, session)
    config = _config_for(root)
    project = config.get("project") or {}
    nav_items = preview_helpers.build_mobile_nav_items(config)

    initial_page = page
    if not initial_page and nav_items:
        visible = next((item for item in nav_items if not item["navHidden"]), None)
        initial_page = str((visible or nav_items[0])["id"])

    raw_variant = str(preview_helpers.mobile_variant_for(prototype, session) or "miniapp").lower()
    mobile_variant = raw_variant if raw_variant in {"miniapp", "h5", "app"} else "miniapp"
    shell_cfg: dict[str, object] = {
        "uid": prototype.tenant_id,
        "pid": prototype.id,
        "filesBase": f"/prototype-files/{prototype.id}/",
        "projectTitle": project.get("name") or project.get("title") or prototype.name,
        "initialPage": initial_page,
        "navItems": nav_items,
        "mobileVariant": mobile_variant,
        "annotate": annotate == "1",
        "explicitPage": bool(page),
        "preferences": preview_helpers.project_theme_preferences(root),
        "runId": active_run_id,
    }

    raw_shell_html = shell_path.read_text(encoding="utf-8").replace(
        'id="mobileShell" class="mobile-shell" data-variant="miniapp"',
        f'id="mobileShell" class="mobile-shell" data-variant="{mobile_variant}"',
        1,
    )
    shell_html = preview_helpers.inject_shell_cfg(raw_shell_html, "__MOBILE_SHELL_CFG__", shell_cfg)
    return HTMLResponse(content=shell_html, headers={"Cache-Control": "no-store"})


@router.get("/prototype-files/{prototype_id}/{path:path}")
def prototype_file(
    prototype_id: str, path: str, request: Request, session: SessionDep, run_id: str = ""
):
    prototype, err_resp = _require_matched_preview(prototype_id, request, session)
    if err_resp is not None or prototype is None:
        return err_resp or preview_helpers.respond_with_fallback(HTTPException(status_code=404))
    if not path.startswith("pages/"):
        return preview_helpers.respond_with_fallback(HTTPException(status_code=404))

    resolved_root, _active_run_id = _resolve_preview_root(prototype, run_id, session)
    root = resolved_root.resolve()
    candidate = (root / path).resolve()
    if root not in candidate.parents or not candidate.is_file():
        return preview_helpers.respond_with_fallback(HTTPException(status_code=404))

    media_type = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
    headers = {
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": preview_helpers.prototype_file_csp(request),
    }
    # HTML 动态补注入 annotate + 后台壳主题桥接，让未落盘重写的存量页面也吃到壳层契约。
    if candidate.suffix.lower() in {".html", ".htm"}:
        doc = ensure_runtime_scripts(candidate.read_text(encoding="utf-8"))
        return Response(content=doc, media_type="text/html", headers=headers)
    return FileResponse(candidate, media_type=media_type, headers=headers)
