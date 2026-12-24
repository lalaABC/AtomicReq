"""Pi-backed effort estimation for a single greenfield requirement.

The model only proposes hours; whether the value may be written, and who may
override it afterwards, is decided here by the controlled server-side pipeline
(ADR-0003: AI proposes, human gate). Business users never hand-enter hours: a
new greenfield requirement is stored with an empty estimate and filled in by
this service, while manual maintenance stays behind `estimate.edit`.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from fastapi import HTTPException, status
from sqlmodel import Session

from app.core.actor import Actor
from app.core.errors import bad_request, not_found
from app.models import Atom, Project, ProjectRequirement
from app.models.base import utcnow
from app.prototype import paths
from app.services import (
    ai_concurrency,
    ai_config_service,
    audit_service,
    guard_rules,
    project_memory_catalog,
    search_service,
)
from app.services.atom_version_service import latest_published_version
from app.services.common import (
    estimate_total,
    normalize_estimate,
    snap_to_half_hour,
)
from app.services.project.access import ensure_editable, require_project_access, touch_project
from app.services.project.greenfield import require_estimate_edit

ESTIMATE_ROLES = ("product", "design", "frontend", "backend", "test")


def _model_error(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail={"code": "MODEL_UNAVAILABLE", "message": message},
    )


def _invoke_estimate(payload: dict[str, Any]) -> dict[str, Any]:
    if not (ai_config_service.MODELS_PATH.exists() and ai_config_service.SETTINGS_PATH.exists()):
        raise _model_error("共享 AI 配置不完整，请先在 Agent 配置中完成模型设置")
    node = shutil.which("node")
    if not node:
        raise _model_error("未找到 Node.js，无法启动 Pi 会话")
    cli = paths.AGENT_CODE_DIR / "estimate-agent" / "src" / "estimate-cli.js"
    if not cli.exists():
        raise _model_error("工时估算 Pi 会话入口不存在")
    try:
        with ai_concurrency.sync_agent_slot():
            proc = subprocess.run(
                [node, str(cli)],
                cwd=paths.AGENT_CODE_DIR,
                env=ai_config_service.agent_env(),
                input=json.dumps(payload, ensure_ascii=False),
                text=True,
                capture_output=True,
                timeout=120,
                check=False,
            )
    except subprocess.TimeoutExpired as exc:
        raise _model_error("模型响应超过 120 秒，请稍后重试") from exc
    except OSError as exc:
        raise _model_error("无法启动 Pi 会话") from exc
    try:
        result = json.loads(proc.stdout.strip())
    except json.JSONDecodeError as exc:
        detail = (proc.stderr or proc.stdout or "无输出").strip()[:300]
        raise _model_error(f"Pi 会话返回无效结果：{detail}") from exc
    if proc.returncode != 0 or not result.get("ok"):
        raise _model_error(str(result.get("error") or "模型调用失败"))
    return result


def _clean_estimate(raw: Any, *, layer: str | None = None) -> dict[str, float]:
    """只保留五个岗位的非负数值，按 0.5 小时步进校准，并做确定性后置修正。

    - 纯后端功能（layer == "backend"，没有页面）不产生设计与前端工时；
    - 各岗位统一按 0.5 小时步进（1 人天 = 8 小时，0.5h 是最小可交付粒度）。
    """
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, float] = {}
    for role in ESTIMATE_ROLES:
        value = raw.get(role)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if value < 0:
            continue
        cleaned[role] = snap_to_half_hour(value)
    if layer == "backend":
        cleaned["design"] = 0.0
        cleaned["frontend"] = 0.0
    return cleaned


def _reference_anchors(session: Session, tenant_id: str, text: str) -> list[dict[str, Any]]:
    """召回同租户已发布标准功能作为公司口径参考锚点。

    `search_service.similar_atoms` 会带回 deprecated 状态；这里再按「原子已发布 +
    存在已发布版本」筛一次，确保草稿、跨租户与已废弃资产都不外泄，并补齐五岗位
    工时与总工时。用 `latest_published_version` 而不是 current_version_id：开了新
    草稿版本的已发布资产，current_version_id 会指向草稿，但仍应作为锚点。相同编码
    只保留一条。
    """
    anchors: list[dict[str, Any]] = []
    seen: set[str] = set()
    for hit in search_service.similar_atoms(session, tenant_id, text=text, limit=5):
        atom = session.get(Atom, hit["atom_id"])
        if atom is None or atom.tenant_id != tenant_id or atom.status != "published":
            continue
        version = latest_published_version(session, atom.id)
        if version is None:
            continue
        if atom.code in seen:
            continue
        seen.add(atom.code)
        anchors.append(_anchor(hit, normalize_estimate(version.estimate)))
    return anchors


def _anchor(hit: dict[str, Any], estimate: dict[str, float]) -> dict[str, Any]:
    return {
        "code": hit.get("code") or "",
        "name": hit.get("name") or "",
        "module_path": hit.get("module_path") or "",
        "estimate": estimate,
        "estimate_total": estimate_total(estimate),
        "similarity": hit.get("similarity"),
    }


def build_estimate_payload(
    project: Project,
    requirement: ProjectRequirement,
    model: str | None = None,
    *,
    reference_atoms: list[dict[str, Any]] | None = None,
    memories: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """组装单条功能工时估算的 Pi 会话输入。"""
    return {
        "project": {
            "code": project.code,
            "name": project.name,
            "industry": project.industry,
            "endpoints": list(project.endpoints or []),
            "tech_stack": list(project.tech_stack or []),
        },
        "requirement": {
            "name": requirement.name,
            "description": requirement.description or "",
            "module_path": requirement.custom_module_path or "",
            "terminal": requirement.terminal or "",
            "layer": requirement.layer or "",
            "page_name": requirement.page_name or "",
            "backend_dependencies": list(requirement.backend_dependencies or []),
        },
        "reference_atoms": reference_atoms or [],
        # 范围红线 + 已拍板决策全文：红线里明确不做的部分不计工时。
        "project_memories": memories or [],
        "model": model or "",
    }


def estimate_requirement(
    session: Session,
    actor: Actor,
    project_id: str,
    requirement_id: str,
    *,
    model: str | None = None,
) -> dict[str, Any]:
    """为一条库外共创功能生成并回填五岗位工时。

    - 标准功能（atom_version_id 非空）的工时由资产库决定，不支持 AI 估算。
    - 工时为空（新增后待生成）时，任何能访问项目的人都能触发；
      已有工时再生成等同改工时，必须持有 estimate.edit。
    """
    project = require_project_access(session, project_id, actor)
    ensure_editable(session, project_id, actor.tenant_id)
    requirement = session.get(ProjectRequirement, requirement_id)
    if (
        requirement is None
        or requirement.tenant_id != actor.tenant_id
        or requirement.project_id != project_id
    ):
        raise not_found("project_requirement", requirement_id)
    if requirement.atom_version_id is not None:
        raise bad_request("ESTIMATE_NOT_SUPPORTED", "标准功能的工时由资产库决定，不支持 AI 估算")
    if estimate_total(requirement.estimate) > 0:
        require_estimate_edit(actor)

    anchor_text = " ".join(
        part
        for part in (
            requirement.name,
            requirement.description or "",
            requirement.custom_module_path or "",
        )
        if part
    )
    reference_atoms = _reference_anchors(session, actor.tenant_id, anchor_text)
    memories = project_memory_catalog.select_relevant_memories(
        session,
        actor.tenant_id,
        project_id,
        keywords=[
            requirement.name,
            requirement.custom_module_path or "",
            requirement.description or "",
        ],
    )
    result = _invoke_estimate(
        build_estimate_payload(
            project, requirement, model, reference_atoms=reference_atoms, memories=memories
        )
    )
    raw_data = result.get("data")
    data = raw_data if isinstance(raw_data, dict) else {}
    raw_estimate = data.get("estimate")
    problems = guard_rules.estimate_problems(raw_estimate)
    if problems:
        raise _model_error(guard_rules.problems_to_message(problems))
    estimate = _clean_estimate(raw_estimate, layer=requirement.layer)
    total = estimate_total(estimate)
    low, high = guard_rules.get_range("estimate.featureHours")
    if not low <= total <= high:
        raise _model_error(f"模型返回的工时合计 {total:g} 小时不在 {low}~{high} 小时之间，请重试")
    reason = str(data.get("reason") or "").strip()[:500]
    used_model = str(result.get("model") or model or "")
    before = normalize_estimate(requirement.estimate)
    requirement.estimate = estimate
    requirement.updated_at = utcnow()
    session.add(requirement)
    audit_service.record(
        session,
        actor,
        object_type="project_requirement",
        object_id=requirement.id,
        action="estimate_ai_generated",
        before={"estimate": before},
        after={"estimate": estimate, "estimate_total": total, "model": used_model},
        reason=reason or None,
    )
    touch_project(session, project_id, actor.tenant_id)
    session.commit()
    session.refresh(requirement)
    return {
        "id": requirement.id,
        "code": requirement.code,
        "name": requirement.name,
        "estimate": estimate,
        "estimate_total": total,
        "model": used_model,
        "reason": reason,
    }
