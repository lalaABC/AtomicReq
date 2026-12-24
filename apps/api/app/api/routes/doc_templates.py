"""文档模板管理接口：支持查看、上传校验、设为默认、下载与删除自定义 .docx 模板。"""

from __future__ import annotations

from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse

from app.api.routes.ai_route_helpers import _require_admin
from app.core.actor import ActorDep
from app.services import doc_template_registry, docx_template_service

router = APIRouter(prefix="/doc-templates", tags=["doc-templates"])

_DOCX_MEDIA = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@router.get("")
def list_doc_templates(
    actor: ActorDep,
    doc_type: Literal["srs", "confirmation", "contract", "other"] | None = Query(default=None),
):
    del actor
    return doc_template_registry.list_templates(doc_type)


@router.post("/validate")
async def validate_doc_template_upload(
    actor: ActorDep,
    file: Annotated[UploadFile, File()],
):
    _require_admin(actor)
    raw = await file.read()
    return docx_template_service.validate_docx_template(raw)


@router.post("")
async def upload_doc_template(
    actor: ActorDep,
    file: Annotated[UploadFile, File()],
    name: Annotated[str, Form()],
    doc_type: Annotated[Literal["srs", "confirmation", "contract", "other"], Form()] = "srs",
    description: Annotated[str, Form()] = "",
    set_default: Annotated[bool, Form()] = False,
):
    _require_admin(actor)
    raw = await file.read()
    return doc_template_registry.save_template(
        name=name,
        doc_type=doc_type,
        filename=file.filename or "template.docx",
        raw_bytes=raw,
        description=description,
        set_default=set_default,
    )


@router.post("/{template_id}/default")
def set_default_doc_template(template_id: str, actor: ActorDep):
    _require_admin(actor)
    return doc_template_registry.set_default_template(template_id)


@router.get("/{template_id}/download")
def download_doc_template(template_id: str, actor: ActorDep):
    del actor
    path, filename = doc_template_registry.get_template_file(template_id)
    disposition = f"attachment; filename=\"template.docx\"; filename*=UTF-8''{quote(filename)}"
    return FileResponse(
        path=path,
        media_type=_DOCX_MEDIA,
        headers={"Content-Disposition": disposition},
    )


@router.delete("/{template_id}")
def delete_doc_template(template_id: str, actor: ActorDep):
    _require_admin(actor)
    doc_template_registry.delete_template(template_id)
    return {"ok": True}
