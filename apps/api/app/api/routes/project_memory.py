"""项目记忆账本接口：列表 / 分层目录 / 人工读写 / AI 提议的人工门禁决策。

全部走 `project_access` 访问校验；写操作（新增 / 编辑 / 确认 / 驳回 / 撤回）
额外要求项目可编辑（锁版项目拒绝修改）。读写一律走 services 层，路由零 SQL。
"""

from fastapi import APIRouter, Depends, Query

from app.api.deps import SessionDep
from app.api.routes.projects_access import project_access
from app.core.actor import ActorDep
from app.schemas.project_memory import (
    ProjectMemoryConfirm,
    ProjectMemoryCreate,
    ProjectMemoryUpdate,
)
from app.services import project_memory_admin, project_memory_catalog

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("/{project_id}/memory", dependencies=[Depends(project_access)])
def list_project_memory(
    project_id: str,
    session: SessionDep,
    actor: ActorDep,
    status: str = Query(default="active", pattern="^(active|pending|all)$"),
    category: str | None = Query(default=None),
):
    """记忆列表 + 统计（pending_count 供顶栏徽标）。"""
    return project_memory_catalog.list_memories(
        session, actor, project_id, status=status, category=category
    )


@router.get("/{project_id}/memory/catalog", dependencies=[Depends(project_access)])
def get_project_memory_catalog(project_id: str, session: SessionDep, actor: ActorDep):
    """L0 + L1 分层目录（调试与前端预览）。"""
    return project_memory_catalog.get_catalog(session, actor, project_id)


@router.post("/{project_id}/memory", dependencies=[Depends(project_access)])
def create_project_memory(
    project_id: str,
    payload: ProjectMemoryCreate,
    session: SessionDep,
    actor: ActorDep,
):
    """人工新增记忆（含质检「豁免此项」写入 waiver），同槽位自动取代旧条。"""
    return project_memory_admin.create_memory(session, actor, project_id, payload)


@router.patch("/{project_id}/memory/{memory_id}", dependencies=[Depends(project_access)])
def update_project_memory(
    project_id: str,
    memory_id: str,
    payload: ProjectMemoryUpdate,
    session: SessionDep,
    actor: ActorDep,
):
    """编辑记忆：新建生效版本取代旧条，绝不原地覆写。"""
    return project_memory_admin.update_memory(session, actor, project_id, memory_id, payload)


@router.post("/{project_id}/memory/{memory_id}/confirm", dependencies=[Depends(project_access)])
def confirm_project_memory(
    project_id: str,
    memory_id: str,
    payload: ProjectMemoryConfirm,
    session: SessionDep,
    actor: ActorDep,
):
    """确认 pending 的 AI 提议为生效（可选带修改后的字段）。"""
    return project_memory_admin.confirm_memory(session, actor, project_id, memory_id, payload)


@router.post("/{project_id}/memory/{memory_id}/reject", dependencies=[Depends(project_access)])
def reject_project_memory(project_id: str, memory_id: str, session: SessionDep, actor: ActorDep):
    """驳回 pending 的 AI 提议。"""
    return project_memory_admin.reject_memory(session, actor, project_id, memory_id)


@router.post("/{project_id}/memory/{memory_id}/withdraw", dependencies=[Depends(project_access)])
def withdraw_project_memory(project_id: str, memory_id: str, session: SessionDep, actor: ActorDep):
    """撤回已生效记忆（红线变化同样留痕）。"""
    return project_memory_admin.withdraw_memory(session, actor, project_id, memory_id)
