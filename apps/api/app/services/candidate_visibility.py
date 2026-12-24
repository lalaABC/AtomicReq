"""候选的可见范围：跨项目候选不可见；租户级候选同租户可读可改，仅管理员可裁决。"""

from sqlalchemy import or_
from sqlmodel import Session, col

from app.core.actor import ROLE_ADMIN, Actor
from app.core.errors import not_found
from app.models import CandidateRequirement
from app.services import project_service


def list_visible(actor: Actor):
    """列表过滤与详情同口径：租户级同租户可见，有项目的按项目权限。"""
    return or_(
        col(CandidateRequirement.project_id).is_(None),
        col(CandidateRequirement.project_id).in_(
            project_service.visible_project_ids_statement(actor)
        ),
    )


def require_visible(session: Session, actor: Actor, row: CandidateRequirement) -> None:
    """读取 / 改草案 / 微调：有项目的按项目权限；租户级同租户即可。"""
    if row.project_id:
        project_service.require_project_access(session, row.project_id, actor)


def require_reviewable(session: Session, actor: Actor, row: CandidateRequirement) -> None:
    """裁决：有项目的按项目权限；租户级只有管理员能裁决。"""
    if row.project_id:
        project_service.require_project_access(session, row.project_id, actor)
    elif actor.role != ROLE_ADMIN:
        raise not_found("candidate_requirement", row.id)
