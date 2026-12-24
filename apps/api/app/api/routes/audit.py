from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.core.actor import ActorDep
from app.core.errors import bad_request, forbidden
from app.services import audit_service, project_service
from app.services.closure_review_service import CLOSURE_REVIEW_OBJECT_TYPE

router = APIRouter(tags=["audit"])


@router.get("/audit-events")
def list_audit_events(
    session: SessionDep,
    actor: ActorDep,
    object_type: str | None = None,
    object_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
):
    if object_type == CLOSURE_REVIEW_OBJECT_TYPE:
        # 闭环审核是项目级只读报告；必须逐项目校验访问权限，不能做租户宽查询。
        if not object_id:
            raise bad_request(
                "PROJECT_ID_REQUIRED",
                "查询项目方案闭环审核留痕必须指定 object_id（项目 id）",
            )
        project_service.require_project_access(session, object_id, actor)
    elif object_type == "project" and object_id:
        # 单项目留痕跟随项目权限，项目负责人不需要「查看审计日志」权限。
        project_service.require_project_access(session, object_id, actor)
    elif not actor.has_permission("audit.view"):
        # 租户宽查询会暴露全租户留痕，必须持有「查看审计日志」权限。
        raise forbidden("AUDIT_VIEW_FORBIDDEN", "查看审计日志需要「查看审计日志」权限")
    # 宽查询默认排除闭环审核，避免通过既有 /audit-events 横向披露其他项目。
    rows = audit_service.list_events(
        session,
        tenant_id=actor.tenant_id,
        object_type=object_type,
        object_id=object_id,
        limit=limit,
    )
    return [
        {
            "id": row.id,
            "actor_id": row.actor_id,
            "role": row.role,
            "at": row.at,
            "object_type": row.object_type,
            "object_id": row.object_id,
            "action": row.action,
            "before": row.before,
            "after": row.after,
            "reason": row.reason,
        }
        for row in rows
    ]
