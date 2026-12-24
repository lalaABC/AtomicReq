"""新建项目落库后的统一收尾：项目审计 + 档案记忆初始化 + 提交。

独立成模块让 lifecycle 的调用点保持一行；初始化与项目创建必须同事务。
"""

from __future__ import annotations

from sqlmodel import Session

from app.core.actor import Actor
from app.models import Project
from app.services import audit_service
from app.services.project_memory_pipeline import initialize_project_memory


def finalize_new_project(
    session: Session, actor: Actor, project: Project, action: str, **extra
) -> None:
    """写项目创建审计、初始化项目记忆并提交；失败时随事务一起回滚。"""
    audit_service.record(
        session,
        actor,
        object_type="project",
        object_id=project.id,
        action=action,
        after={"code": project.code, "name": project.name, **extra},
    )
    initialize_project_memory(session, actor, project)
    session.commit()


def ensure_project_memory(session: Session, actor: Actor, project: Project) -> Project:
    """已存在项目缺档案记忆时补写（自愈）；只有真正写入才提交。"""
    if initialize_project_memory(session, actor, project) is not None:
        session.commit()
    return project
