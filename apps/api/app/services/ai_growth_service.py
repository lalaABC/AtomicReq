"""Pi-backed asset growth draft generation.

The model produces a sanitized candidate draft only. A human must still review
and accept it before the existing atom service writes the standard library.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from fastapi import HTTPException, status
from sqlmodel import Session

from app.core.actor import Actor
from app.models import Atom, CandidateRequirement
from app.prototype import paths
from app.services import (
    ai_concurrency,
    ai_config_service,
    candidate_service,
    guard_rules,
    project_service,
    search_service,
)
from app.services.atom_version_service import latest_published_version


def _model_error(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail={"code": "MODEL_UNAVAILABLE", "message": message},
    )


def _similar_assets(session: Session, tenant_id: str, raw_text: str) -> list[dict[str, Any]]:
    """召回同租户已发布标准功能，供模型区分新功能 / 变体 / 规则流程。

    只保留「原子已发布 + 存在已发布版本」的命中，草稿、废弃与跨租户资产不外泄。
    用 `latest_published_version` 而不是 current_version_id：开了新草稿版本的已发布
    资产，current_version_id 会指向草稿，但仍应作为相似资产参考。
    """
    assets: list[dict[str, Any]] = []
    seen: set[str] = set()
    for hit in search_service.similar_atoms(session, tenant_id, text=raw_text, limit=5):
        atom = session.get(Atom, hit["atom_id"])
        if atom is None or atom.tenant_id != tenant_id or atom.status != "published":
            continue
        version = latest_published_version(session, atom.id)
        if version is None:
            continue
        if atom.code in seen:
            continue
        seen.add(atom.code)
        assets.append(
            {
                "code": atom.code,
                "name": hit.get("name") or atom.name,
                "module_path": hit.get("module_path") or atom.module_path,
                "statement": hit.get("statement") or version.statement,
                "similarity": hit.get("similarity"),
            }
        )
    return assets


def _invoke_agent(
    raw_text: str,
    project_id: str | None,
    model: str | None,
    *,
    similar_assets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not (ai_config_service.MODELS_PATH.exists() and ai_config_service.SETTINGS_PATH.exists()):
        raise _model_error("共享 AI 配置不完整，请先在 Agent 配置中完成模型设置")
    node = shutil.which("node")
    if not node:
        raise _model_error("未找到 Node.js，无法启动 Pi 会话")
    cli = paths.AGENT_CODE_DIR / "growth-agent" / "src" / "growth-cli.js"
    if not cli.exists():
        raise _model_error("资产成长 Pi 会话入口不存在")
    try:
        with ai_concurrency.sync_agent_slot():
            proc = subprocess.run(
                [node, str(cli)],
                cwd=paths.AGENT_CODE_DIR,
                env=ai_config_service.agent_env(),
                input=json.dumps(
                    {
                        "raw_text": raw_text,
                        "project_id": project_id,
                        "similar_assets": similar_assets or [],
                        "model": model or "",
                    },
                    ensure_ascii=False,
                ),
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


def _confidence_value(value: Any) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.5


def _original_hours(data: dict[str, Any], estimate: Any) -> float:
    raw_roi = data.get("roi")
    roi = raw_roi if isinstance(raw_roi, dict) else {}
    raw_orig = roi.get("original_hours", data.get("original_hours"))
    if raw_orig is None:
        return candidate_service.sum_estimate_hours(estimate)
    try:
        return float(raw_orig)
    except (TypeError, ValueError):
        return candidate_service.sum_estimate_hours(estimate)


def _reuse_factor(data: dict[str, Any]) -> float:
    raw_roi = data.get("roi")
    roi = raw_roi if isinstance(raw_roi, dict) else {}
    raw_factor = roi.get("reuse_factor", data.get("reuse_factor"))
    try:
        factor = (
            float(raw_factor) if raw_factor is not None else candidate_service.DEFAULT_REUSE_FACTOR
        )
    except (TypeError, ValueError):
        return candidate_service.DEFAULT_REUSE_FACTOR
    if factor <= 0 or factor > 1.0:
        return candidate_service.DEFAULT_REUSE_FACTOR
    return factor


def draft_candidate(
    session: Session,
    actor: Actor,
    *,
    raw_text: str,
    project_id: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    if project_id:
        project_service.require_project_access(session, project_id, actor)
    similar_assets = _similar_assets(session, actor.tenant_id, raw_text)
    result = _invoke_agent(raw_text, project_id, model, similar_assets=similar_assets)
    data = result.get("data")
    if not isinstance(data, dict):
        raise _model_error("模型未返回候审草案")
    known_codes = [str(asset.get("code") or "") for asset in similar_assets]
    problems = guard_rules.growth_problems(data, known_codes, candidate_service.PROMOTION_TYPES)
    if problems:
        raise _model_error(guard_rules.problems_to_message(problems))
    code = str(data["code"]).strip()
    name = str(data["name"]).strip()
    statement = str(data["statement"]).strip()
    sanitized = str(data["sanitized_text"]).strip()
    similar_code = str(data.get("similar_atom_code") or "").strip()
    confidence_value = _confidence_value(data.get("confidence"))
    estimate = data.get("estimate") if isinstance(data.get("estimate"), dict) else {}
    promotion_type = str(data["promotion_type"]).strip()
    original_hours = _original_hours(data, estimate)
    roi = candidate_service.calculate_promotion_roi(max(0.0, original_hours), _reuse_factor(data))

    draft = {
        "code": code,
        "name": name,
        "statement": statement,
        "module_path": str(data["module_path"]).strip(),
        "domain": data.get("domain"),
        "sanitized_text": sanitized,
        "promotion_type": promotion_type,
        "similar_atom_code": similar_code or None,
        "estimate": estimate,
        "roi": roi,
        "acceptance": [
            str(item).strip() for item in data.get("acceptance") or [] if str(item).strip()
        ],
        "confidence": confidence_value,
        "reply": data.get("reply") or "",
        "questions": data.get("questions") or [],
        "model": result.get("model") or model or "",
    }
    candidate = CandidateRequirement(
        tenant_id=actor.tenant_id,
        project_id=project_id,
        raw_text=sanitized,
        statement=statement,
        module_path=draft["module_path"],
        confidence=confidence_value,
        draft=draft,
        review_status="pending",
    )
    session.add(candidate)
    session.commit()
    session.refresh(candidate)
    return candidate_service.candidate_dict(candidate)
