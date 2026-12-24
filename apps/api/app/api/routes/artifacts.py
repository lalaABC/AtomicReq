"""项目产物目录（只读聚合接口）。

挂在 router.py 而不是 main.py：proto-html-agent 分支正在改 main.py，本分支不碰。
"""

from fastapi import APIRouter

from app.api.deps import SessionDep
from app.core.actor import ActorDep
from app.services import artifact_service

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("/{project_id}/artifacts")
def list_project_artifacts(project_id: str, session: SessionDep, actor: ActorDep):
    return artifact_service.list_artifacts(session, actor, project_id)
