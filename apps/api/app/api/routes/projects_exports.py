import base64
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field

from app.api.deps import SessionDep
from app.api.routes.projects_access import project_access
from app.core.actor import ActorDep
from app.core.errors import bad_request
from app.services import project_export_service, prototype_package_service

router = APIRouter()

_MAX_DIAGRAMS = 10
_MAX_DIAGRAM_BYTES = 4 * 1024 * 1024


class ExportDiagramPayload(BaseModel):
    title: str = Field(default="业务流程图", max_length=120)
    png_base64: str = Field(min_length=1)


class DocxExportRequest(BaseModel):
    audience: Literal["customer", "internal"] = "customer"
    template_id: str | None = None
    diagrams: list[ExportDiagramPayload] = Field(default_factory=list, max_length=_MAX_DIAGRAMS)


@router.get("/{project_id}/prototype-package", dependencies=[Depends(project_access)])
def prototype_package(project_id: str, session: SessionDep, actor: ActorDep):
    """项目需求 → 原型装配包（prototype-package/1），供生成器零模型映射。"""
    return prototype_package_service.build_package(session, project_id, actor.tenant_id)


@router.get("/{project_id}/export/preview", dependencies=[Depends(project_access)])
def preview_project_export(
    project_id: str,
    session: SessionDep,
    actor: ActorDep,
    audience: Literal["customer", "internal"] = Query(default="customer"),
    version_id: str | None = None,
):
    return project_export_service.preview_project_scope(
        session, actor, project_id, audience=audience, version_id=version_id
    )


@router.get("/{project_id}/export", dependencies=[Depends(project_access)])
def export_project(
    project_id: str,
    session: SessionDep,
    actor: ActorDep,
    format: Literal["docx", "xlsx", "md"] = Query(default="docx"),
    audience: Literal["customer", "internal"] = Query(default="customer"),
    template_id: str | None = Query(default=None),
):
    content, media_type, disposition = project_export_service.export_project_scope(
        session,
        actor,
        project_id,
        fmt=format,
        audience=audience,
        template_id=template_id,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": disposition},
    )


@router.post("/{project_id}/export/docx", dependencies=[Depends(project_access)])
def export_project_docx_with_diagrams(
    project_id: str,
    body: DocxExportRequest,
    session: SessionDep,
    actor: ActorDep,
):
    """导出 Word 文档，支持前端预渲染的 Mermaid 流程图 PNG 内嵌。"""
    decoded_diagrams: list[dict[str, object]] = []
    for item in body.diagrams:
        raw_b64 = item.png_base64.split(",", 1)[-1].strip()
        try:
            png_bytes = base64.b64decode(raw_b64, validate=True)
        except Exception as exc:
            raise bad_request("INVALID_DIAGRAM_IMAGE", f"流程图「{item.title}」编码无效") from exc
        if len(png_bytes) > _MAX_DIAGRAM_BYTES:
            raise bad_request("DIAGRAM_TOO_LARGE", f"流程图「{item.title}」超过 4MB 上限")
        decoded_diagrams.append({"title": item.title, "png_bytes": png_bytes})

    content, media_type, disposition = project_export_service.export_project_scope(
        session,
        actor,
        project_id,
        fmt="docx",
        audience=body.audience,
        diagrams=decoded_diagrams,
        template_id=body.template_id,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": disposition},
    )
