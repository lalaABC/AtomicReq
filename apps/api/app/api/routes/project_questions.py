"""澄清问题答复与批量默认处置接口（从 routes/projects.py 拆出）。

routes/projects.py 已达 py-size 上限；本文件承接确认问题的写接口，
读接口（列表 / 确认状态）仍留在 projects.py。
"""

from fastapi import APIRouter, Depends

from app.api.deps import SessionDep
from app.api.routes.projects_access import project_access
from app.core.actor import ActorDep
from app.schemas.atom import ConfirmationUpdate
from app.services import project_review_questions

router = APIRouter(prefix="/projects", tags=["projects"])


@router.patch(
    "/{project_id}/confirmation-questions/{run_id}/{index}",
    dependencies=[Depends(project_access)],
)
def update_question(
    project_id: str,
    run_id: str,
    index: int,
    payload: ConfirmationUpdate,
    session: SessionDep,
    actor: ActorDep,
):
    """答复或修改一条澄清问题；答案同步沉淀为项目决策记忆。"""
    return project_review_questions.update_question(
        session, actor, project_id, run_id, index, payload
    )


@router.post(
    "/{project_id}/confirmation-questions/resolve-defaults",
    dependencies=[Depends(project_access)],
)
def resolve_default_questions(
    project_id: str,
    session: SessionDep,
    actor: ActorDep,
    keep_latest: int = 0,
):
    """批量把未决问题按行业常规默认做法兜底（不沉淀决策记忆）。"""
    return project_review_questions.resolve_default_questions(
        session, actor, project_id, keep_latest=keep_latest
    )
