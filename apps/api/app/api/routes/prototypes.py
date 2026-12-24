"""原型生成 API：项目索引、预览会话、标注、局部修订、锁定页与离线包下载。

运行（runs）相关端点见 prototype_runs.py；本模块严禁直接执行 DB 读写。
"""

from __future__ import annotations

import io
import json
import re
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from app.api.deps import SessionDep
from app.core.actor import ActorDep
from app.core.config import settings
from app.models import Prototype
from app.prototype import package_prototype
from app.prototype.preview_token import COOKIE_NAME, issue_preview_token
from app.schemas.prototype import (
    AnnotationCreate,
    AnnotationUpdate,
    FormFieldChange,
    LockedPagesUpdate,
    PrototypeCreate,
    PrototypeUpdate,
    ReviseRequest,
)
from app.services import (
    project_service,
    prototype_annotation_service,
    prototype_package_service,
    prototype_revision_service,
    prototype_service,
)

router = APIRouter(prefix="/prototypes", tags=["prototypes"])


def _detail(session: Session, prototype: Prototype) -> dict[str, Any]:
    payload = prototype_service.serialize(prototype)
    payload["routes"] = prototype_service.project_routes(prototype)
    return payload


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _require(session: Session, actor: Any, prototype_id: str) -> Prototype:
    prototype = prototype_service.require_prototype(session, prototype_id, actor.tenant_id)
    return prototype_service.require_prototype_access(session, prototype, actor)


@router.get("")
def list_prototypes(
    session: SessionDep,
    actor: ActorDep,
    project_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    return prototype_service.list_prototypes(
        session, actor, project_id=project_id, limit=limit, offset=offset
    )


@router.post("")
def create_prototype(session: SessionDep, actor: ActorDep, payload: PrototypeCreate) -> dict:
    prototype = prototype_service.create_prototype(session, actor, payload)
    return _detail(session, prototype)


@router.get("/{prototype_id}")
def get_prototype(prototype_id: str, session: SessionDep, actor: ActorDep) -> dict:
    return _detail(session, _require(session, actor, prototype_id))


@router.patch("/{prototype_id}")
def update_prototype(
    prototype_id: str, payload: PrototypeUpdate, session: SessionDep, actor: ActorDep
) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    prototype = prototype_service.update_prototype(session, actor, prototype, payload)
    return _detail(session, prototype)


@router.delete("/{prototype_id}")
def delete_prototype(prototype_id: str, session: SessionDep, actor: ActorDep) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    prototype_service.delete_prototype(session, actor, prototype)
    return {"deleted": prototype_id}


def _zip_disposition(name: str, fallback_id: str) -> str:
    safe_base = re.sub(r'[\\/:*?"<>|\r\n]+', "-", (name or "").strip()).strip("- ")
    filename = f"{safe_base or fallback_id}-prototype.zip"
    ascii_fallback = re.sub(r"[^A-Za-z0-9._-]+", "-", filename).strip("-")
    if not ascii_fallback.endswith(".zip"):
        ascii_fallback = f"{fallback_id}-prototype.zip"
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{quote(filename)}"


@router.get("/{prototype_id}/download-zip")
def download_prototype_zip(
    prototype_id: str, session: SessionDep, actor: ActorDep
) -> StreamingResponse:
    """校验租户归属后，打包完整可离线双击浏览的 ZIP 下载流（含 index.html 与本地资源）。"""
    prototype = _require(session, actor, prototype_id)
    base_dir = prototype_service.dir_for(prototype)
    if not base_dir.is_dir() or not (base_dir / "config.js").is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "PROTOTYPE_ARTIFACT_NOT_FOUND",
                "message": "原型产物目录不存在，请先生成原型页面",
            },
        )
    try:
        zip_bytes, page_count = package_prototype.build_offline_zip_bytes(
            base_dir, name=prototype.name
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PROTOTYPE_EMPTY_ARTIFACT", "message": str(exc)},
        ) from exc

    if page_count < 1:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "PROTOTYPE_EMPTY_ARTIFACT",
                "message": "当前原型尚无可打包的页面产物",
            },
        )
    disposition = _zip_disposition(prototype.name, prototype.id)
    return StreamingResponse(
        io.BytesIO(zip_bytes),
        media_type="application/zip",
        headers={"Content-Disposition": disposition},
    )


@router.get("/{prototype_id}/routes")
def get_routes(prototype_id: str, session: SessionDep, actor: ActorDep) -> dict:
    prototype = _require(session, actor, prototype_id)
    return {"routes": prototype_service.project_routes(prototype)}


@router.post("/{prototype_id}/preview-session")
def preview_session(
    prototype_id: str, response: Response, session: SessionDep, actor: ActorDep
) -> dict:
    """下发只读预览 cookie；iframe 与文件路由靠它鉴权。"""
    prototype = _require(session, actor, prototype_id)
    token = issue_preview_token(prototype.id, prototype.tenant_id, actor.id)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=settings.PROTOTYPE_PREVIEW_COOKIE_MINUTES * 60,
        httponly=True,
        samesite="lax",
        path="/",
        secure=False,
    )
    return {
        "expiresIn": settings.PROTOTYPE_PREVIEW_COOKIE_MINUTES * 60,
        "viewerUrl": f"/prototype-viewer/{prototype.id}",
        "adminUrl": f"/prototype-admin/{prototype.id}",
    }


@router.get("/{prototype_id}/annotations")
def list_annotations(prototype_id: str, session: SessionDep, actor: ActorDep) -> dict:
    prototype = _require(session, actor, prototype_id)
    return {"annotations": prototype_annotation_service.list_annotations(session, prototype)}


@router.post("/{prototype_id}/annotations")
def add_annotation(
    prototype_id: str, payload: AnnotationCreate, session: SessionDep, actor: ActorDep
) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    row = prototype_annotation_service.add_annotation(session, actor, prototype, payload)
    return {"id": row.id, "pageId": row.page_id, "selector": row.selector, "note": row.note}


@router.patch("/{prototype_id}/annotations/{annotation_id}")
def update_annotation(
    prototype_id: str,
    annotation_id: str,
    payload: AnnotationUpdate,
    session: SessionDep,
    actor: ActorDep,
) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    row = prototype_annotation_service.update_annotation(
        session, actor, prototype, annotation_id, payload
    )
    return {"id": row.id, "note": row.note, "status": row.status}


@router.delete("/{prototype_id}/annotations/{annotation_id}")
def delete_annotation(
    prototype_id: str, annotation_id: str, session: SessionDep, actor: ActorDep
) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    prototype_annotation_service.delete_annotation(session, actor, prototype, annotation_id)
    return {"deleted": annotation_id}


@router.post("/{prototype_id}/revise")
def revise(prototype_id: str, payload: ReviseRequest, session: SessionDep, actor: ActorDep) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    return prototype_revision_service.revise_page(session, actor, prototype, payload)


@router.post("/{prototype_id}/pages/{page_id}/fields")
def revise_form_field(
    prototype_id: str,
    page_id: str,
    payload: FormFieldChange,
    session: SessionDep,
    actor: ActorDep,
) -> dict:
    prototype = _require(session, actor, prototype_id)
    return prototype_revision_service.revise_form_field(session, actor, prototype, page_id, payload)


@router.put("/{prototype_id}/locked-pages")
def update_locked_pages(
    prototype_id: str,
    payload: LockedPagesUpdate,
    session: SessionDep,
    actor: ActorDep,
) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    prototype = prototype_service.set_locked_pages(session, actor, prototype, payload.locked_pages)
    return _detail(session, prototype)


@router.post("/{prototype_id}/pages/{page_id}/lock")
def lock_page(
    prototype_id: str,
    page_id: str,
    session: SessionDep,
    actor: ActorDep,
) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    prototype = prototype_service.lock_page(session, actor, prototype, page_id)
    return _detail(session, prototype)


@router.delete("/{prototype_id}/pages/{page_id}/lock")
def unlock_page(
    prototype_id: str,
    page_id: str,
    session: SessionDep,
    actor: ActorDep,
) -> dict:
    prototype = _require(session, actor, prototype_id)
    project_service.ensure_editable(session, prototype.project_id, actor.tenant_id)
    prototype = prototype_service.unlock_page(session, actor, prototype, page_id)
    return _detail(session, prototype)


@router.get("/{prototype_id}/package")
def get_package(prototype_id: str, session: SessionDep, actor: ActorDep) -> dict:
    prototype = _require(session, actor, prototype_id)
    return prototype_package_service.build_package(session, prototype.project_id, actor.tenant_id)
