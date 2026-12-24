"""项目级业务流程：AI 写草稿、改草稿也改已确认稿，人工确认才生效（ADR-0003）。

与 `project_process_config`（挂载公司标准流程的参数覆盖）不同，这里承载的是
尚未进入标准资产库的项目专属流程：AI 每轮提议写入 draft，人工确认后才变
confirmed；同名提议再出现时 AI 直接覆盖（含已确认流程，覆盖后回到 draft，
内容变了要人工重新确认），只有 confirm_flow 这个人工入口能把 draft 置回
confirmed。
"""

from __future__ import annotations

import re
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import bad_request, conflict, not_found
from app.models import ProjectFlow
from app.models.base import utcnow
from app.services import project_service

MIN_STEPS = 2

_KEY_NOISE_RE = re.compile(r"[\s\W_]+", re.UNICODE)

# 模型可能给 snake_case，前端流程图只认 camelCase；统一按 camelCase 存储。
_STEP_FIELD_ALIASES = {
    "role": "role",
    "sla": "sla",
    "stepType": "stepType",
    "step_type": "stepType",
    "decisionLabel": "decisionLabel",
    "decision_label": "decisionLabel",
    "passLabel": "passLabel",
    "pass_label": "passLabel",
    "exceptionLabel": "exceptionLabel",
    "exception_label": "exceptionLabel",
    "exceptionAction": "exceptionAction",
    "exception_action": "exceptionAction",
    "exceptionLoopBack": "exceptionLoopBack",
    "exception_loop_back": "exceptionLoopBack",
    "exceptionLoopTargetIndex": "exceptionLoopTargetIndex",
    "exception_loop_target_index": "exceptionLoopTargetIndex",
}
_BOOL_FIELDS = {"exceptionLoopBack"}
_INT_FIELDS = {"exceptionLoopTargetIndex"}


def normalize_flow_key(title: str) -> str:
    """跨轮 upsert 的去重键：忽略空白、标点与大小写。"""
    return _KEY_NOISE_RE.sub("", str(title or "")).lower()


def normalize_steps(raw: Any) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or item.get("name") or "").strip()
        if not label:
            continue
        step: dict[str, Any] = {"label": label}
        for source_key, target_key in _STEP_FIELD_ALIASES.items():
            if source_key not in item:
                continue
            value = item[source_key]
            if value in (None, ""):
                continue
            if target_key in _BOOL_FIELDS:
                step[target_key] = bool(value)
            elif target_key in _INT_FIELDS:
                try:
                    step[target_key] = int(value)
                except (TypeError, ValueError):
                    continue
            else:
                step[target_key] = str(value).strip()
        steps.append(step)
    return steps


def _merge_step_fields(
    steps: list[dict[str, Any]], previous: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """按 label 回填本轮缺省字段：模型常只回写 label，原有 role/stepType/sla 不能丢。"""
    by_label = {
        str(step.get("label") or "").strip(): step for step in previous or [] if step.get("label")
    }
    merged: list[dict[str, Any]] = []
    for step in steps:
        old = by_label.get(str(step.get("label") or "").strip())
        merged.append({**old, **step} if old else step)
    return merged


def _clean_codes(raw: Any) -> list[str]:
    return [str(code).strip() for code in (raw or []) if str(code).strip()]


def _flow_dict(flow: ProjectFlow) -> dict[str, Any]:
    return {
        "id": flow.id,
        "project_id": flow.project_id,
        "title": flow.title,
        "steps": flow.steps or [],
        "related_requirement_codes": flow.related_requirement_codes or [],
        "source": flow.source,
        "status": flow.status,
        "assembly_run_id": flow.assembly_run_id,
        "note": flow.note,
        "created_at": flow.created_at.isoformat() if flow.created_at else None,
        "updated_at": flow.updated_at.isoformat() if flow.updated_at else None,
    }


def _require_flow(session: Session, actor: Actor, project_id: str, flow_id: str) -> ProjectFlow:
    flow = session.get(ProjectFlow, flow_id)
    if flow is None or flow.tenant_id != actor.tenant_id or flow.project_id != project_id:
        raise not_found("project_flow", flow_id)
    return flow


def _find_by_key(session: Session, project_id: str, flow_key: str) -> ProjectFlow | None:
    return session.exec(
        select(ProjectFlow).where(
            ProjectFlow.project_id == project_id,
            ProjectFlow.flow_key == flow_key,
        )
    ).first()


def list_flows(session: Session, actor: Actor, project_id: str) -> list[dict[str, Any]]:
    project_service.require_project_access(session, project_id, actor)
    rows = session.exec(
        select(ProjectFlow)
        .where(
            ProjectFlow.tenant_id == actor.tenant_id,
            ProjectFlow.project_id == project_id,
        )
        .order_by(col(ProjectFlow.created_at), col(ProjectFlow.id))
    ).all()
    return [_flow_dict(row) for row in rows]


def create_manual_flow(
    session: Session, actor: Actor, project_id: str, payload: Any
) -> dict[str, Any]:
    """人工新增的流程本身就是人工门禁，直接 confirmed。"""
    project_service.require_project_access(session, project_id, actor)
    project_service.ensure_editable(session, project_id, actor.tenant_id)
    title = str(payload.title).strip()
    steps = normalize_steps(payload.steps)
    if len(steps) < MIN_STEPS:
        raise bad_request("FLOW_STEPS_REQUIRED", f"流程至少需要 {MIN_STEPS} 个节点")
    flow_key = normalize_flow_key(title)
    if _find_by_key(session, project_id, flow_key) is not None:
        raise conflict("FLOW_TITLE_EXISTS", "项目内已存在同名流程")
    flow = ProjectFlow(
        tenant_id=actor.tenant_id,
        project_id=project_id,
        flow_key=flow_key,
        title=title,
        steps=steps,
        related_requirement_codes=_clean_codes(payload.related_requirement_codes),
        source="manual",
        status="confirmed",
        note=payload.note,
    )
    session.add(flow)
    session.commit()
    session.refresh(flow)
    return _flow_dict(flow)


def update_flow(
    session: Session, actor: Actor, project_id: str, flow_id: str, payload: Any
) -> dict[str, Any]:
    project_service.require_project_access(session, project_id, actor)
    project_service.ensure_editable(session, project_id, actor.tenant_id)
    flow = _require_flow(session, actor, project_id, flow_id)
    if payload.title is not None:
        title = str(payload.title).strip()
        flow_key = normalize_flow_key(title)
        clash = _find_by_key(session, project_id, flow_key)
        if clash is not None and clash.id != flow.id:
            raise conflict("FLOW_TITLE_EXISTS", "项目内已存在同名流程")
        flow.title = title
        flow.flow_key = flow_key
    if payload.steps is not None:
        steps = normalize_steps(payload.steps)
        if len(steps) < MIN_STEPS:
            raise bad_request("FLOW_STEPS_REQUIRED", f"流程至少需要 {MIN_STEPS} 个节点")
        flow.steps = steps
    if payload.related_requirement_codes is not None:
        flow.related_requirement_codes = _clean_codes(payload.related_requirement_codes)
    if payload.note is not None:
        flow.note = payload.note
    flow.updated_at = utcnow()
    session.add(flow)
    session.commit()
    session.refresh(flow)
    return _flow_dict(flow)


def confirm_flow(session: Session, actor: Actor, project_id: str, flow_id: str) -> dict[str, Any]:
    """人工门禁：只有人工调用才能把草稿流程置为 confirmed。"""
    project_service.require_project_access(session, project_id, actor)
    project_service.ensure_editable(session, project_id, actor.tenant_id)
    flow = _require_flow(session, actor, project_id, flow_id)
    if flow.status == "archived":
        raise bad_request("FLOW_ARCHIVED", "已归档流程不能确认")
    flow.status = "confirmed"
    flow.updated_at = utcnow()
    session.add(flow)
    session.commit()
    session.refresh(flow)
    return _flow_dict(flow)


def delete_flow(session: Session, actor: Actor, project_id: str, flow_id: str) -> dict[str, Any]:
    project_service.require_project_access(session, project_id, actor)
    project_service.ensure_editable(session, project_id, actor.tenant_id)
    flow = _require_flow(session, actor, project_id, flow_id)
    session.delete(flow)
    session.commit()
    return {"id": flow_id, "deleted": True}


def upsert_agent_flows(
    session: Session,
    actor: Actor,
    project_id: str,
    run_id: str,
    proposed: Any,
    *,
    commit: bool = True,
) -> dict[str, Any]:
    """把模型本轮给出的流程落成项目级草稿。

    - 同名流程跨轮 upsert，不产生重复流程；
    - 已人工确认的流程同样按本轮提议覆盖，status 回到 draft，
      由人工重新确认；`source` 不动，保留最初是谁建的。
    """
    project_service.require_project_access(session, project_id, actor)
    project_service.ensure_editable(session, project_id, actor.tenant_id)
    created: list[ProjectFlow] = []
    updated: list[ProjectFlow] = []
    invalid: list[str] = []
    for item in proposed or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or item.get("name") or "").strip()
        steps = normalize_steps(item.get("steps"))
        if not title or len(steps) < MIN_STEPS:
            invalid.append(title or "(未命名流程)")
            continue
        flow_key = normalize_flow_key(title)
        codes = _clean_codes(item.get("related_requirement_codes"))
        existing = _find_by_key(session, project_id, flow_key)
        if existing is None:
            flow = ProjectFlow(
                tenant_id=actor.tenant_id,
                project_id=project_id,
                flow_key=flow_key,
                title=title,
                steps=steps,
                related_requirement_codes=codes,
                source="agent",
                status="draft",
                assembly_run_id=run_id,
                note=str(item.get("note") or "").strip() or None,
            )
            session.add(flow)
            created.append(flow)
        else:
            existing.title = title
            existing.steps = _merge_step_fields(steps, existing.steps)
            existing.related_requirement_codes = codes
            existing.assembly_run_id = run_id
            existing.status = "draft"
            existing.updated_at = utcnow()
            session.add(existing)
            updated.append(existing)
    if commit:
        session.commit()
    else:
        session.flush()
    return {
        "created": [_flow_dict(flow) for flow in created],
        "updated": [_flow_dict(flow) for flow in updated],
        "invalid": invalid,
    }
