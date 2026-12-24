from contextlib import asynccontextmanager
from typing import Any

import jwt
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from app.api.router import api_router
from app.api.routes import prototype_preview
from app.core.config import settings
from app.core.db import create_all, engine
from app.core.rls_context import current_tenant_id
from app.core.security import decode_token
from app.core.tenancy import init_db
from app.prototype import paths as prototype_paths
from app.services import ai_config_service, ai_document_jobs, ai_prompt_store, prototype_run_service


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.AUTO_CREATE_TABLES:
        create_all()
    with Session(engine) as session:
        init_db(session)
        ai_document_jobs.recover_interrupted_jobs(session)
        prototype_run_service.recover_interrupted_runs(session)
    prototype_paths.ensure_dirs()
    ai_config_service.ensure_seeded()
    ai_prompt_store.ensure_all()
    yield


app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5180",
        "http://127.0.0.1:5180",
    ],
    allow_origin_regex=(
        r"^http://(192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+"
        r"|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?$"
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def tenant_rls_context(request: Request, call_next):
    if not settings.RLS_ENABLED:
        return await call_next(request)
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        try:
            payload = decode_token(authorization.split(" ", 1)[1])
        except jwt.InvalidTokenError:
            return await call_next(request)
        tenant_id = payload.get("tenant_id")
        if isinstance(tenant_id, str) and tenant_id:
            context_token = current_tenant_id.set(tenant_id)
            try:
                return await call_next(request)
            finally:
                current_tenant_id.reset(context_token)
    return await call_next(request)


app.include_router(api_router, prefix=settings.API_V1_STR)

# 预览壳与页面文件：不走 /api/v1，用短时预览 cookie 鉴权。
app.include_router(prototype_preview.router)


class CORSStaticFiles(StaticFiles):
    """公开只读静态资源：为无同源沙箱 iframe（origin=null）补齐字体与脚本 CORS 头。"""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers.setdefault("Access-Control-Allow-Origin", "*")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "cross-origin")
        return response


# 公开静态资源：vendor、annotate.js、admin shell 的 JS/CSS（不含页面数据）。
if prototype_paths.STATIC_DIR.is_dir():
    app.mount(
        "/static", CORSStaticFiles(directory=prototype_paths.STATIC_DIR), name="prototype-static"
    )
if prototype_paths.ADMIN_SHELL_DIR.is_dir():
    app.mount(
        "/admin-shell-assets",
        StaticFiles(directory=prototype_paths.ADMIN_SHELL_DIR),
        name="prototype-admin-shell",
    )

# 单页控制台构建产物（apps/web-next）。只有构建过才挂载；未构建时 Vite dev server 仍可独立运行。
WEB_DIST_DIR = prototype_paths.REPO_ROOT / "apps" / "web-next" / "dist"
if WEB_DIST_DIR.is_dir():
    if (WEB_DIST_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=WEB_DIST_DIR / "assets"), name="web-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        route_root = full_path.partition("/")[0]
        reserved = {
            "api",
            "prototype",
            "web-preview",
            "apps",
            "static",
            "admin-shell-assets",
            "docs",
            "openapi.json",
        }
        if route_root in reserved or route_root.startswith("prototype-"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (WEB_DIST_DIR / full_path).resolve()
        if full_path and WEB_DIST_DIR in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(WEB_DIST_DIR / "index.html")


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    # FastAPI 的 HTTPException.detail 允许任意 JSON 结构，基类注解只写了 str。
    raw_detail: Any = exc.detail
    detail = raw_detail if isinstance(raw_detail, str) else "Request failed"
    code = "HTTP_ERROR"
    if isinstance(raw_detail, dict):
        code = str(raw_detail.get("code") or code)
        detail = str(raw_detail.get("message") or detail)
    error: dict[str, Any] = {"code": code, "message": detail}
    if isinstance(raw_detail, dict) and isinstance(raw_detail.get("details"), dict):
        error["details"] = raw_detail["details"]
    return JSONResponse(
        status_code=exc.status_code,
        content={"success": False, "error": error},
        headers=getattr(exc, "headers", None),
    )
