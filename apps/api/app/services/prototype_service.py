"""原型项目的业务层：DB 索引、锁页保护、staging 校验与 runs 管理。"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, cast

from sqlalchemy import ColumnElement, delete, func
from sqlmodel import Session, col, select

from app.core.actor import ROLE_ADMIN, Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import Project, Prototype, PrototypeAnnotation, PrototypeRun
from app.models.base import utcnow
from app.models.source import PROJECT_STAGE_LEAD, PROJECT_STAGE_PROTOTYPING, PROJECT_STAGE_SCOPING
from app.prototype import paths
from app.prototype.core import project_config
from app.services import (
    ai_config_service,
    audit_service,
    project_service,
    prototype_generation_staging,
)
from app.services.prototype_generation_staging import (
    ArtifactValidationError as ArtifactValidationError,
)
from app.services.prototype_generation_staging import StagingContext as StagingContext


def dir_for(prototype: Prototype) -> Path:
    """解析产物目录：<数据根>/tenants/<租户>/projects/<项目>/prototypes/<原型>。"""
    if not prototype.project_id:
        # 迁移前的历史草稿没有项目，无处落盘，一律当作不存在
        raise not_found("prototype", prototype.id)
    return paths.prototype_dir(prototype.tenant_id, prototype.project_id, prototype.id)


def agent_env(prototype: Prototype, *, run_id: str | None = None) -> dict[str, str]:
    """Node agent 子进程环境：注入本次运行的 租户 + 项目 + 原型 id（生成期再加运行 id）。"""
    env = ai_config_service.agent_env()
    env.update(
        {
            "PROTOTYPE_TENANT_ID": prototype.tenant_id,
            "PROTOTYPE_PROJECT_ID": str(prototype.project_id or ""),
            "PROTOTYPE_ID": prototype.id,
        }
    )
    if run_id:
        env["PROTOTYPE_RUN_ID"] = run_id
    return env


def _ensure_dir(prototype: Prototype) -> Path:
    target = dir_for(prototype)
    target.mkdir(parents=True, exist_ok=True)
    return target


def require_prototype(session: Session, prototype_id: str, tenant_id: str) -> Prototype:
    prototype = session.get(Prototype, prototype_id)
    if prototype is None or prototype.tenant_id != tenant_id:
        raise not_found("prototype", prototype_id)
    return prototype


def require_prototype_access(session: Session, prototype: Prototype, actor: Actor) -> Prototype:
    if not prototype.project_id:
        raise not_found("prototype", prototype.id)
    project_service.require_project_access(session, prototype.project_id, actor)
    return prototype


def _channel_counts(config: dict[str, Any]) -> dict[str, int]:
    counts = {"admin": 0, "mobile": 0, "screen": 0}
    for _mod, mtype, page in project_config.iter_pages(config):
        ch = project_config.page_channel(mtype, page)
        counts[ch] = counts.get(ch, 0) + 1
    return counts


def refresh_stats(session: Session, prototype: Prototype) -> None:
    config = project_config.parse_config_js(dir_for(prototype) / project_config.CONFIG_NAME)
    prototype.page_count = project_config.count_pages(config)
    prototype.channels = _channel_counts(config)
    session.add(prototype)
    if prototype.page_count > 0:
        project = session.get(Project, prototype.project_id)
        if project is not None and project.stage in (
            PROJECT_STAGE_LEAD,
            PROJECT_STAGE_SCOPING,
            "draft",
            "assembling",
        ):
            project.stage = PROJECT_STAGE_PROTOTYPING
            session.add(project)


def prepare_generation_staging(prototype: Prototype, run_id: str) -> StagingContext:
    """基于现有正式产物创建 staging 副本，记录已锁页哈希用于提升前核验。"""
    base = dir_for(prototype)
    stage_dir, locked_hashes, baseline_ids = prototype_generation_staging.prepare_staging_dir(
        base, run_id, _locked_page_set(prototype)
    )
    return StagingContext(
        stage_dir=stage_dir,
        locked_hashes=locked_hashes,
        baseline_ids=baseline_ids,
    )


def validate_generation_staging(
    prototype: Prototype,
    stage: StagingContext | Path,
    approved_pages: list[str],
    approved_endpoints: list[str],
    *,
    allow_partial_missing: bool = False,
) -> list[dict[str, Any]]:
    """校验 staging 中路由、锁页物理完整性与单页 HTML 安全性。"""
    return prototype_generation_staging.validate_staging_artifacts(
        prototype,
        stage,
        approved_pages,
        approved_endpoints,
        _locked_page_set(prototype),
        allow_partial_missing=allow_partial_missing,
    )


def promote_generation_staging(
    prototype: Prototype, stage: StagingContext | Path, run_id: str
) -> None:
    stage_dir = stage.stage_dir if isinstance(stage, StagingContext) else stage
    prototype_generation_staging.replace_generation_files(dir_for(prototype), stage_dir, run_id)


def cleanup_generation_staging(prototype: Prototype, stage: StagingContext | Path) -> None:
    stage_dir = stage.stage_dir if isinstance(stage, StagingContext) else stage
    shutil.rmtree(stage_dir, ignore_errors=True)


def _normalize_locked_pages(page_ids: list[str] | set[str] | None) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in page_ids or []:
        pid = str(raw or "").strip()
        if pid and pid not in seen:
            seen.add(pid)
            result.append(pid)
    return result


def _locked_page_set(prototype: Prototype) -> set[str]:
    return set(_normalize_locked_pages(prototype.locked_pages))


def ensure_pages_unlocked(prototype: Prototype, page_ids: list[str] | set[str]) -> None:
    targets = {str(pid or "").strip() for pid in page_ids if str(pid or "").strip()}
    blocked = sorted(targets & _locked_page_set(prototype))
    if blocked:
        raise conflict(
            "PROTOTYPE_PAGE_LOCKED",
            f"页面已启用人工精修锁，请先解锁再重绘（{', '.join(blocked)}）",
        )


def set_locked_pages(
    session: Session, actor: Actor, prototype: Prototype, page_ids: list[str]
) -> Prototype:
    before = list(prototype.locked_pages or [])
    normalized = _normalize_locked_pages(page_ids)
    prototype.locked_pages = normalized
    prototype.updated_at = utcnow()
    session.add(prototype)
    audit_service.record(
        session,
        actor,
        object_type="prototype",
        object_id=prototype.id,
        action="locked_pages_updated",
        before={"locked_pages": before},
        after={"locked_pages": normalized},
    )
    session.commit()
    session.refresh(prototype)
    return prototype


def lock_page(session: Session, actor: Actor, prototype: Prototype, page_id: str) -> Prototype:
    pid = str(page_id or "").strip()
    if not pid:
        raise bad_request("PAGE_ID_REQUIRED", "page_id 不能为空")
    current = _normalize_locked_pages(prototype.locked_pages)
    if pid not in current:
        current.append(pid)
    return set_locked_pages(session, actor, prototype, current)


def unlock_page(session: Session, actor: Actor, prototype: Prototype, page_id: str) -> Prototype:
    pid = str(page_id or "").strip()
    if not pid:
        raise bad_request("PAGE_ID_REQUIRED", "page_id 不能为空")
    current = [item for item in _normalize_locked_pages(prototype.locked_pages) if item != pid]
    return set_locked_pages(session, actor, prototype, current)


def serialize(prototype: Prototype, *, with_urls: bool = True) -> dict[str, Any]:
    locked = _normalize_locked_pages(prototype.locked_pages)
    payload: dict[str, Any] = {
        "id": prototype.id,
        "projectId": prototype.project_id,
        "name": prototype.name,
        "status": prototype.status,
        "packageVersion": prototype.package_version,
        "pageCount": prototype.page_count,
        "channels": prototype.channels or {},
        "lockedPages": locked,
        "locked_pages": locked,
        "createdBy": prototype.created_by,
        "createdAt": prototype.created_at.isoformat() if prototype.created_at else None,
        "updatedAt": prototype.updated_at.isoformat() if prototype.updated_at else None,
    }
    if with_urls:
        payload["viewerUrl"] = f"/prototype-viewer/{prototype.id}"
        payload["adminUrl"] = f"/prototype-admin/{prototype.id}"
    return payload


def list_prototypes(
    session: Session,
    actor: Actor,
    *,
    project_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    tenant_filter = cast(ColumnElement[bool], Prototype.tenant_id == actor.tenant_id)
    conditions: list[ColumnElement[bool]] = [
        tenant_filter,
        cast(ColumnElement[bool], col(Prototype.project_id).is_not(None)),
    ]
    if project_id:
        project_service.require_project_access(session, project_id, actor)
        conditions.append(cast(ColumnElement[bool], Prototype.project_id == project_id))
    elif actor.role != ROLE_ADMIN:
        conditions.append(
            cast(
                ColumnElement[bool],
                col(Prototype.project_id).in_(project_service.visible_project_ids_statement(actor)),
            )
        )
    total = session.exec(select(func.count()).select_from(Prototype).where(*conditions)).one()
    rows = session.exec(
        select(Prototype)
        .where(*conditions)
        .order_by(col(Prototype.updated_at).desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return {"total": int(total), "items": [serialize(row, with_urls=False) for row in rows]}


def create_prototype(session: Session, actor: Actor, payload: Any) -> Prototype:
    project_id = str(payload.project_id or "").strip()
    if not project_id:
        raise bad_request("PROJECT_REQUIRED", "新建原型必须选择所属项目")
    project_service.require_project_access(session, project_id, actor)
    project_service.ensure_editable(session, project_id, actor.tenant_id)
    existing = session.exec(
        select(Prototype).where(
            Prototype.tenant_id == actor.tenant_id,
            Prototype.project_id == project_id,
            Prototype.name == payload.name,
        )
    ).first()
    if existing:
        raise conflict("PROTOTYPE_NAME_EXISTS", f"原型名称已存在：{payload.name}")

    prototype = Prototype(
        tenant_id=actor.tenant_id,
        project_id=project_id,
        name=payload.name,
        status="draft",
        created_by=actor.id,
    )
    session.add(prototype)
    session.flush()
    target = _ensure_dir(prototype)
    project_config.write_config_js(target, prototype.name, "v1.0", [])
    audit_service.record(
        session,
        actor,
        object_type="prototype",
        object_id=prototype.id,
        action="created",
        after={"name": prototype.name, "projectId": prototype.project_id},
    )
    session.commit()
    session.refresh(prototype)
    return prototype


def update_prototype(
    session: Session, actor: Actor, prototype: Prototype, payload: Any
) -> Prototype:
    if payload.name and payload.name != prototype.name:
        duplicate = session.exec(
            select(Prototype).where(
                Prototype.tenant_id == prototype.tenant_id,
                Prototype.project_id == prototype.project_id,
                Prototype.name == payload.name,
                Prototype.id != prototype.id,
            )
        ).first()
        if duplicate:
            raise conflict("PROTOTYPE_NAME_EXISTS", f"原型名称已存在：{payload.name}")
        before = prototype.name
        prototype.name = payload.name
        config_path = dir_for(prototype) / project_config.CONFIG_NAME
        config = project_config.parse_config_js(config_path)
        config.setdefault("project", {})["name"] = payload.name
        project_config.write_config_js(
            dir_for(prototype),
            payload.name,
            str((config.get("project") or {}).get("version") or "v1.0"),
            [r for r in (config.get("routes") or []) if isinstance(r, dict)],
            config.get("nav"),
        )
        audit_service.record(
            session,
            actor,
            object_type="prototype",
            object_id=prototype.id,
            action="renamed",
            before={"name": before},
            after={"name": prototype.name},
        )
    session.add(prototype)
    session.commit()
    session.refresh(prototype)
    return prototype


def delete_prototype(session: Session, actor: Actor, prototype: Prototype) -> None:
    target = dir_for(prototype)
    if target.exists():
        shutil.rmtree(target)
    session.exec(
        delete(PrototypeAnnotation).where(
            cast(ColumnElement[bool], PrototypeAnnotation.prototype_id == prototype.id)
        )
    )
    session.exec(
        delete(PrototypeRun).where(
            cast(ColumnElement[bool], PrototypeRun.prototype_id == prototype.id)
        )
    )
    session.delete(prototype)
    audit_service.record(
        session,
        actor,
        object_type="prototype",
        object_id=prototype.id,
        action="deleted",
        before={"name": prototype.name},
    )
    session.commit()


def project_routes(prototype: Prototype) -> list[dict[str, Any]]:
    config = project_config.parse_config_js(dir_for(prototype) / project_config.CONFIG_NAME)
    items: list[dict[str, Any]] = []
    for module_title, module_type, page in project_config.iter_pages(config):
        pid = str(page.get("id") or "")
        if not pid:
            continue
        filename = project_config.page_filename(page)
        items.append(
            {
                "id": pid,
                "title": page.get("title") or page.get("name") or pid,
                "channel": project_config.page_channel(module_type, page),
                "module": page.get("module") or module_title,
                "navHidden": project_config.is_nav_hidden(page),
                "url": f"/prototype-files/{prototype.id}/pages/{filename}",
            }
        )
    return items
