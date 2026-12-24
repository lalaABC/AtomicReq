"""项目评审产出文档导出接口（从 routes/projects.py 拆出）。

routes/projects.py 已达 py-size 上限；本文件承接合同技术附件与内部版、客户版
Word 的导出，路由路径、依赖与响应头保持不变。
"""

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import FileResponse

from app.api.deps import SessionDep
from app.api.routes.projects_access import project_access
from app.core.actor import ActorDep
from app.services.project_review_document import (
    build_contract_attachment,
    build_customer_word,
    build_internal_word,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("/{project_id}/reviews/{review_id}/contract", dependencies=[Depends(project_access)])
def export_project_contract(
    project_id: str,
    review_id: str,
    session: SessionDep,
    actor: ActorDep,
    version: int | None = Query(None, ge=1),
    approved_hash: str | None = None,
):
    path, review = build_contract_attachment(
        session, actor, project_id, review_id, version, approved_hash
    )
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=f"合同技术附件-R{review.version}.docx",
        headers=_review_headers(review),
    )


def _review_headers(review):
    return {
        "X-Baseline-Hash": review.baseline_hash,
        "X-Review-Hash": review.approved_hash,
        "X-Review-Version": f"R{review.version}",
        "Cache-Control": "private, no-store",
    }


@router.get(
    "/{project_id}/reviews/{review_id}/internal-word", dependencies=[Depends(project_access)]
)
def export_internal_word(
    project_id: str,
    review_id: str,
    session: SessionDep,
    actor: ActorDep,
    version: int | None = Query(None, ge=1),
    approved_hash: str | None = None,
):
    content, review = build_internal_word(
        session, actor, project_id, review_id, version, approved_hash
    )
    return _word_response(content, review, "internal")


@router.get(
    "/{project_id}/reviews/{review_id}/customer-word", dependencies=[Depends(project_access)]
)
def export_customer_word(
    project_id: str,
    review_id: str,
    session: SessionDep,
    actor: ActorDep,
    version: int | None = Query(None, ge=1),
    approved_hash: str | None = None,
):
    content, review = build_customer_word(
        session, actor, project_id, review_id, version, approved_hash
    )
    return _word_response(content, review, "customer")


def _word_response(content, review, audience):
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            **_review_headers(review),
            "Content-Disposition": f'attachment; filename="{audience}-R{review.version}.docx"',
        },
    )
